"""Consumidor de evento (Azure Bus Service) en Order Service."""

from datetime import datetime, timezone
import os
import json
import time
from dotenv import load_dotenv
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from sqlalchemy import select
import sqlalchemy
from app.azure.publisher import publish_event
from app.database import SessionLocal
from app.models import Orden, ItemOrden, HistorialEstadoPago
from app.functions.logger import logger

load_dotenv()

SERVICE_BUS_CONNECTION = os.getenv("AZURE_SERVICE_BUS_CONNECTION")
TOPIC_NAME = os.getenv("TOPIC_NAME_CONSUMER")
SUBSCRIPTION_NAME = os.getenv("SUBSCRIPTION_NAME_CONSUMER")
PAID = "approved"
PROCESSING = "in progress"


def process_payment_event(payment_data: dict, session=None) -> bool:
    """
    Procesa un evento de pago recibido:
    1) Busca la orden por ID.
    2) Si el estado del pago es 'approved', actualiza el estado de la orden y su historial.
    """

    order_id = payment_data.get("order_id")
    payment_status = payment_data.get("status")

    if not order_id or not payment_status:
        logger.warning(
            "Evento de pago inválido: falta order_id='%s' o payment_status='%s'",
            order_id,
            payment_status,
        )
        return False

    external_session = session is not None
    db = session or SessionLocal()

    try:
        with db.begin():
            orden = db.get(Orden, order_id)
            if not orden:
                logger.warning("Orden no encontrada con ID %s", order_id)
                return False

            items_rows = (
                db.execute(select(ItemOrden).where(ItemOrden.orden_id == order_id))
                .scalars()
                .all()
            )

            historial = db.execute(
                select(HistorialEstadoPago).where(
                    HistorialEstadoPago.orden_id == order_id
                )
            ).scalar_one_or_none()

            # Si no está aprobado, no hacemos update a payment_status
            if payment_status.lower() != PAID:
                logger.info(
                    "Estado de pago '%s' no requiere acción para orden %s",
                    payment_status,
                    order_id,
                )
                return True

            # --- CORRECCIÓN CLAVE: actualizar la columna mapeada payment_status ---
            orden.payment_status = PAID
            orden.status = PROCESSING

            try:
                orden.updated_at = datetime.now(timezone.utc)
            except Exception:
                # si no puedes asignar (por políticas), lo dejamos en manos de onupdate
                pass

            # actualizar historial (su columna es estado_pago en tu modelo)
            if historial:
                historial.estado_pago = PAID

            # forzar que SQLAlchemy emita los UPDATEs ahora
            db.flush()

            # preparar datos para publicar fuera de la tx
            items = [
                {
                    "producto_id": it.producto_id,
                    "variante_id": it.variante_id,
                    "quantity": it.quantity,
                }
                for it in items_rows
            ]
            event_data = {
                "order_id": order_id,
                "items": items,
                "status": payment_status,
            }

            # Si llegamos aquí, la transacción ya se commiteó
            logger.info("Orden %s actualizada a estado PAGADO", order_id)

            # Publicar evento fuera de la tx para evitar inconsistencias si hay rollback
            publish_event(
                order_data=event_data, subject="order_paid", event_type="OrderPaid"
            )
            return True

    except (sqlalchemy.exc.SQLAlchemyError, AttributeError, ValueError) as e:
        # db.begin() ya hace rollback automáticamente si sale excepción dentro
        logger.exception("Error al procesar evento de pago: %s", e)
        return False
    finally:
        if not external_session:
            db.close()

        # try:
        #     # 1) Buscar orden
        #     orden = db.execute(
        #         select(Orden).where(Orden.id == order_id)
        #     ).scalar_one_or_none()

        #     if not orden:
        #         logger.warning("Orden no encontrada con ID %s", order_id)
        #         return

        #     items = (
        #         db.execute(select(ItemOrden).where(ItemOrden.orden_id == order_id))
        #         .scalars()
        #         .all()
        #     )

        #     # 2) Buscar historial de pago
        #     historial = db.execute(
        #         select(HistorialEstadoPago).where(
        #             HistorialEstadoPago.orden_id == order_id
        #         )
        #     ).scalar_one_or_none()

        #     # 3) Si está aprobado, actualizar y publicar evento
        #     if payment_status.lower() == "approved":
        #         orden.estado_pago = PAID
        #         if historial:
        #             historial.estado_pago = PAID

        #         db.commit()
        #         logger.info("Orden %s actualizada a estado PAGADO", order_id)

        #         items = [
        #             {
        #                 "producto_id": item.producto_id,
        #                 "variante_id": item.variante_id,
        #                 "quantity": item.quantity
        #             }
        #             for item in items
        #         ]
        #         # Prepara datos del evento
        #         event_data = {
        #             "order_id": order_id,
        #             "items": items,
        #             "status": payment_status,
        #         }
        #         # Publica el evento genérico
        #         publish_event(
        #             order_data=event_data, subject="order_paid", event_type="OrderPaid"
        #         )

        #     else:
        #         logger.info(
        #             "ℹEstado de pago '%s' no requiere acción para orden %s",
        #             payment_status,
        #             order_id,
        #         )

        # except (sqlalchemy.exc.SQLAlchemyError, AttributeError, ValueError) as e:
        #     db.rollback()
        #     logger.exception("❌ Error al procesar evento de pago: %s", e)


def handle_message(message: ServiceBusMessage) -> bool:
    """
    Procesa un mensaje recibido desde Azure Service Bus que contiene un evento de pago.
    Maneja errores de forma controlada para evitar que un fallo interrumpa el procesamiento.
    """

    try:
        # Concatenar y decodificar el cuerpo del mensaje
        body_bytes = b"".join(message.body)
        body = json.loads(body_bytes.decode("utf-8"))

        return process_payment_event(body)

    except json.JSONDecodeError as e:
        logger.error("Error decodificando JSON del mensaje: %s", e)
        return False
    except Exception as e:
        logger.exception("Error inesperado al manejar el mensaje: %s", e)
        return False


def consume_events():
    """
    Escucha y procesa mensajes del topic de pagos en Azure Service Bus.
    """

    with ServiceBusClient.from_connection_string(SERVICE_BUS_CONNECTION) as client:
        receiver = client.get_subscription_receiver(
            topic_name=TOPIC_NAME, subscription_name=SUBSCRIPTION_NAME
        )

        with receiver:
            logger.info("[🔄] Order Service esperando eventos de pago...")

            while True:
                try:
                    messages = receiver.receive_messages(
                        max_message_count=10,
                        max_wait_time=5,  # espera máxima para recibir mensajes
                    )

                    for msg in messages:
                        try:
                            ok = handle_message(msg)
                            if ok:
                                receiver.complete_message(msg)
                            else:
                                # según política: abandonar para reintento o enviar a dead-letter
                                receiver.abandon_message(msg)
                        except Exception as e:
                            logger.exception(
                                "Error procesando mensaje individual: %s", e
                            )

                    time.sleep(1)  # Evita consumo excesivo de CPU

                except KeyboardInterrupt:
                    logger.info("Escucha detenida manualmente.")
                    break
                except Exception as e:  # pylint: disable=broad-exception-caught
                    logger.exception("Error al recibir mensajes del bus %s : ", {e})
                    time.sleep(5)  # Espera antes de reintentar


if __name__ == "__main__":
    consume_events()
