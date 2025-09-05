"""Crud para opraciones del servicio de orden"""

import datetime
from typing import List, Optional
from fastapi import HTTPException
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from app.functions.build_item import build_item_from_variant
from app.models import Orden, ItemOrden, HistorialEstadoPago
from app.schemas import OrdenCreate, OrdenOut
from app.functions.logger import logger
from app.azure.publisher import publish_event


def create_order(db: Session, orden_create: OrdenCreate) -> Orden:
    """
    Crea una orden a partir de una lista mínima de variantes,
    construye automáticamente cada ítem con snapshot y valida stock.
    También registra historial y publica evento de orden creada.
    """

    # 1) CONSTRUIR ITEMS COMPLETOS
    items_creados = []
    for entrada in orden_create.items:
        item = build_item_from_variant(
            variante_id=entrada.variante_id, quantity=entrada.quantity
        )
        if item is None:
            raise HTTPException(
                500,
                f"No se pudo construir el ítem para la variante {entrada.variante_id}",
            )
        items_creados.append(item)

    logger.info("Todos los ítems fueron construidos correctamente")

    # 2) CREAR INSTANCIA DE ORDEN
    nueva_orden = Orden(
        user_id=orden_create.user_id,
        currency=orden_create.currency,
        total_amount=round(sum(item.subtotal for item in items_creados), 2),
        shipping_address=(
            orden_create.shipping_address.dict()
            if orden_create.shipping_address
            else None
        ),
        user_snapshot=(
            orden_create.user_snapshot.dict() if orden_create.user_snapshot else None
        ),
        status="pending",
        payment_status="pending",
    )

    # 3) AÑADIR ITEMS A LA ORDEN
    for item in items_creados:
        nueva_orden.items.append(
            ItemOrden(
                producto_id=item.producto_id,
                variante_id=item.variante_id,
                quantity=item.quantity,
                unit_price=item.unit_price,
                subtotal=item.subtotal,
                snapshot=item.snapshot.dict() if item.snapshot else None,
            )
        )

    # 4) HISTORIAL DE PAGO INICIAL
    nueva_orden.historial_pago.append(
        HistorialEstadoPago(estado_pago=nueva_orden.payment_status)
    )

    # 5) PERSISTIR EN BD
    try:
        logger.info("Guardando orden en la base de datos...")
        db.add(nueva_orden)
        db.commit()
        db.refresh(nueva_orden)

    except Exception as exc:
        db.rollback()
        logger.exception("Error al guardar la orden:")
        raise HTTPException(500, "Error interno al crear la orden") from exc

    # 6) PUBLICAR EVENTO
    try:
        logger.info("📡 Publicando evento ‘orden_creada’…")
        orden_out = OrdenOut.model_validate(nueva_orden)
        publish_event(
            orden_out.model_dump(), subject="order_created", event_type="OrderCreated"
        )
        logger.info("Evento publicado")
    except Exception as exc:  # pylint: disable=broad-exception-caught
        logger.warning(
            "Falló la publicación del evento para orden %s: %s", nueva_orden.id, exc
        )

    return nueva_orden


def get_order(db: Session, order_id: str) -> Optional[Orden]:
    """Obtener una orden"""
    return db.query(Orden).filter(Orden.id == order_id).first()


def get_orders_by_user_by_owner(db: Session, user_id: str) -> list[Orden]:
    """Obtiene todas las órdenes de un usuario por su user_id"""
    return db.query(Orden).filter(Orden.user_id == user_id).all()


# TO ADMINS


def list_orders_pag_users(db: Session, skip: int = 0, limit: int = 10) -> List[Orden]:
    """Listado de las órdenes con paginación"""
    return db.query(Orden).order_by(Orden.id.desc()).offset(skip).limit(limit).all()


def get_order_detail(db: Session, order_id: str) -> Orden:
    """Ver detalle de una orden"""
    orden = db.query(Orden).filter(Orden.id == order_id).first()
    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")
    return orden


def update_order_status(db: Session, order_id: str, new_status: str) -> Orden:
    """Actualizar estado de una orden"""
    orden = get_order_detail(db, order_id)
    orden.status = new_status
    orden.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(orden)
    return orden


def update_payment_status(db: Session, order_id: str, new_status: str) -> Orden:
    """Actualizar estado de pago"""
    orden = get_order_detail(db, order_id)

    historial = HistorialEstadoPago(
        orden_id=orden.id,
        estado_pago=new_status,
        timestamp=datetime.utcnow(),
    )
    db.add(historial)

    orden.payment_status = new_status
    orden.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(orden)
    return orden


def get_order_items(db: Session, order_id: str) -> List[ItemOrden]:
    """Ver items de una orden"""
    return db.query(ItemOrden).filter(ItemOrden.orden_id == order_id).all()


def cancel_order(db: Session, order_id: str) -> Orden:
    """Cancelar orden"""
    orden = get_order_detail(db, order_id)
    if orden.payment_status == "paid":
        orden.payment_status = "refunded"
        historial = HistorialEstadoPago(
            orden_id=orden.id,
            estado_pago="refunded",
            timestamp=datetime.utcnow(),
        )
        db.add(historial)

    orden.status = "cancelled"
    orden.updated_at = datetime.utcnow()
    db.commit()
    db.refresh(orden)
    return orden


def delete_order(db: Session, order_id: str):
    """Eliminar una orden (solo si no tiene pago confirmado)"""
    orden = get_order_detail(db, order_id)
    if orden.payment_status == "paid":
        raise HTTPException(
            status_code=400, detail="No se puede eliminar una orden pagada"
        )
    db.delete(orden)
    db.commit()
    return {"detail": "Orden eliminada correctamente"}


def get_order_stats(db: Session):
    """Estadísticas avanzadas de órdenes en SQL Server"""

    # --- Ventas totales (solo aprobadas) ---
    total_order_paid = (
        db.query(func.sum(Orden.total_amount))
        .filter(Orden.payment_status == "approved")
        .scalar()
    ) or 0

    # --- Ventas totales (solo pendientes) ---
    total_order_pending = (
        db.query(func.sum(Orden.total_amount))
        .filter(Orden.payment_status == "pending")
        .scalar()
    ) or 0

    # --- Total por mes ---
    total_por_mes_query = (
        db.query(
            func.concat(
                func.year(Orden.created_at), "-", func.month(Orden.created_at)
            ).label("mes"),
            func.count(Orden.id),
        )
        .group_by(func.year(Orden.created_at), func.month(Orden.created_at))
        .all()
    )
    total_orders_per_month = [
        {"mes": mes, "cantidad": count} for mes, count in total_por_mes_query
    ]

    # --- Por estado ---
    por_estado_query = (
        db.query(Orden.status, func.count(Orden.id)).group_by(Orden.status).all()
    )
    orders_by_state = [
        {"estado": estado, "cantidad": count} for estado, count in por_estado_query
    ]

    # --- Producto más vendido ---
    top_15_products_by_orders = db.execute(
        text(
            """
            SELECT TOP 15
                JSON_VALUE(snapshot, '$.title') AS producto,
                SUM(quantity) AS total_ordenes
            FROM items_orden
            GROUP BY JSON_VALUE(snapshot, '$.title')
            ORDER BY SUM(quantity) DESC
        """
        )
    ).fetchall()

    top_15_products_list = [
        {"producto": row.producto, "total_ordenes": row.total_ordenes}
        for row in top_15_products_by_orders
    ]

    # --- Top 15 best customers ---
    top_15_customers = db.execute(
        text(
            """
            SELECT TOP 15
                JSON_VALUE(user_snapshot, '$.email') AS email,
                COUNT(*) AS total_ordenes,
                SUM(CASE WHEN payment_status = 'approved' THEN 1 ELSE 0 END) AS ordenes_pagadas,
                SUM(CASE WHEN payment_status = 'approved' THEN total_amount ELSE 0 END) AS monto_pagado
            FROM ordenes
            GROUP BY JSON_VALUE(user_snapshot, '$.email')
            ORDER BY COUNT(*) DESC;
        """
        )
    ).fetchall()

    top_15_customers_list = [
        {
            "email": row.email,
            "total_ordenes": row.total_ordenes,
            "ordenes_pagadas": row.ordenes_pagadas,
            "monto_pagado": row.monto_pagado,
        }
        for row in top_15_customers
    ]
    
    

    return {
        "ventas_totales_pagadas": total_order_paid,
        "ventas_totales_pendientes": total_order_pending,
        "ordenes_por_mes": total_orders_per_month,
        "ordenes_por_estado": orders_by_state,
        "top_productos_ordenes": top_15_products_list,
        "top_clientes": top_15_customers_list,
    }


def get_orders_by_user(db: Session, user_id: int) -> List[Orden]:
    """Obtener órdenes de un Usuario"""
    return db.query(Orden).filter(Orden.user_id == user_id).all()
