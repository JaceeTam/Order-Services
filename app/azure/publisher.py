"""Publicador de eventos en Azure Service Bus con reintentos y trazabilidad"""

import os
import json
import uuid
import time
from datetime import datetime
from azure.servicebus import ServiceBusClient, ServiceBusMessage
from azure.core.exceptions import (
    AzureError,
    HttpResponseError,
    ClientAuthenticationError,
    ResourceExistsError,
)
from requests.exceptions import RequestException
from app.functions.logger import logger

CONNECTION_STR = os.getenv("AZURE_SERVICE_BUS_CONNECTION")
TOPIC_NAME = os.getenv("TOPIC_NAME_PUBLISHER")
MAX_RETRIES = 3


def serialize_dates(obj):
    """Serizaliza las fechas para que sea compatible con JSON"""
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Type {type(obj)} not serializable")


def publish_event(order_data: dict, subject: str, event_type: str) -> None:
    """
    Publica un evento de orden en Azure Service Bus con identificador único y reintentos.
    """
    message_id = str(uuid.uuid4())
    intentos = 0

    while intentos < MAX_RETRIES:
        try:
            with ServiceBusClient.from_connection_string(
                conn_str=CONNECTION_STR
            ) as client:
                sender = client.get_topic_sender(topic_name=TOPIC_NAME)
                with sender:
                    body = json.dumps(order_data, default=serialize_dates)

                    message = ServiceBusMessage(
                        body=body,
                        message_id=message_id,
                        subject=subject,
                        application_properties={
                            "event_type": event_type,
                            "usuario_id": order_data.get("usuario_info", {}).get(
                                "email", "desconocido"
                            ),
                        },
                    )
                    sender.send_messages(message)
                    logger.info("Evento enviado con éxito. ID %s ", {message_id})
                    return

        except (
            HttpResponseError,
            ClientAuthenticationError,
            ResourceExistsError,
            AzureError,
        ) as e:
            intentos += 1
            logger.error(
                "Intento %d/%d - Error de Azure Service Bus: %s",
                intentos,
                MAX_RETRIES,
                e,
            )
            time.sleep(1.5)

        except (ValueError, TypeError, json.JSONDecodeError) as e:
            logger.error("Error de serialización de datos %s : ", e)
            break

        except (ConnectionError, TimeoutError, RequestException, OSError) as e:
            intentos += 1
            logger.error(
                "Intento %d/%d - Error de conexión o del sistema: %s",
                intentos,
                MAX_RETRIES,
                e,
            )
            time.sleep(1.5)

    logger.critical("[FATAL] No se pudo enviar el evento tras múltiples intentos.")
