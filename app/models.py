"""Modelo del servicio de orden de productos"""

# pylint: disable=not-callable

import uuid
from sqlalchemy import (
    Integer,
    Column,
    DateTime,
    String,
    Float,
    ForeignKey,
    func,
    JSON,
)
from sqlalchemy.orm import declarative_base, relationship

Base = declarative_base()


def generar_uuid():
    """Genera un UUID único como cadena"""
    return str(uuid.uuid4())


class Orden(Base):
    """Representa una orden o pedido realizado por un usuario"""

    __tablename__ = "ordenes"

    id = Column(String(40), primary_key=True, default=generar_uuid)
    user_id = Column(String(50), nullable=False)
    user_snapshot = Column(JSON, nullable=True)
    status = Column(String(20), nullable=False, default="pending")
    payment_status = Column(String(20), nullable=False, default="pending")
    currency = Column(String(5), nullable=False, default="PEN")
    total_amount = Column(Float, nullable=False)
    shipping_address = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now())

    # Relaciones
    items = relationship(
        "ItemOrden", back_populates="orden", cascade="all, delete-orphan"
    )

    historial_pago = relationship(
        "HistorialEstadoPago", back_populates="orden", cascade="all, delete-orphan"
    )


class ItemOrden(Base):
    """Representa un producto específico dentro de una orden"""

    __tablename__ = "items_orden"

    id = Column(String(40), primary_key=True, default=generar_uuid)
    orden_id = Column(String(40), ForeignKey("ordenes.id"), nullable=False, index=True)
    producto_id = Column(Integer, nullable=False)
    variante_id = Column(Integer, nullable=False)
    quantity = Column(Integer, nullable=False)
    unit_price = Column(Float, nullable=False)
    subtotal = Column(Float, nullable=False)
    snapshot = Column(JSON, nullable=True)

    orden = relationship("Orden", back_populates="items")


class HistorialEstadoPago(Base):
    """Representa el historial de cambios de estado de pago de una orden"""

    __tablename__ = "historial_estados_pago"

    id = Column(String(40), primary_key=True, default=generar_uuid)
    orden_id = Column(String(40), ForeignKey("ordenes.id"), nullable=False, index=True)
    estado_pago = Column(String(40), nullable=False)
    timestamp = Column(DateTime(timezone=True), server_default=func.now())

    orden = relationship("Orden", back_populates="historial_pago")
