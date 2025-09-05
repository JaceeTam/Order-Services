"""Esquemas para el manejo de información para la base de datos"""

# pylint: disable=no-self-argument
from typing import List, Optional
from datetime import datetime
from pydantic import BaseModel, Field


class SnapshotProducto(BaseModel):
    """Datos básicos del producto al momento de la orden"""

    title: str
    description: str
    picture_url: str
    quantity: int
    price: float

    model_config = {"from_attributes": True}


class ItemOrdenEntradaMinima(BaseModel):
    """Entrada mínima: solo variante y cantidad"""

    variante_id: int
    quantity: int

    model_config = {"from_attributes": True}


class ItemOrdenCreate(BaseModel):
    """Entrada para crear un ítem de orden con detalles mínimos y snapshot"""

    producto_id: int
    variante_id: int
    quantity: int
    unit_price: float
    subtotal: float
    snapshot: Optional[SnapshotProducto] = None

    model_config = {"from_attributes": True}


class ItemOrdenOut(ItemOrdenCreate):
    """Esquema de un ítem de orden almacenado"""

    id: str = Field(alias="id")

    model_config = {"from_attributes": True}


class UserData(BaseModel):
    """Datos del usuario al momento de la orden"""

    name: str
    surname: str
    email: str
    area_code: str = "51"
    phone_number: int
    identification_type: str
    identification_number: str
    installments: int

    model_config = {"from_attributes": True}


class ShippingAddress(BaseModel):
    """Dirección de envío de la orden"""

    address_zip_code: str
    address_street_name: str
    address_street_number: str

    model_config = {"from_attributes": True}


class OrdenCreate(BaseModel):
    """Entrada para crear una nueva orden"""

    user_id: str
    currency: str = "PEN"
    items: List[ItemOrdenEntradaMinima]
    user_snapshot: Optional[UserData] = None
    shipping_address: Optional[ShippingAddress] = None
    total_amount: Optional[float] = None

    model_config = {"from_attributes": True}


class OrdenOut(BaseModel):
    """Respuesta de una orden existente"""

    id: str
    user_id: str
    status: str
    payment_status: str
    currency: str
    total_amount: float
    user_snapshot: Optional[UserData] = None
    shipping_address: Optional[ShippingAddress] = None
    items: List[ItemOrdenOut]
    created_at: datetime
    updated_at: Optional[datetime] = None

    model_config = {"from_attributes": True}


class HistorialEstadoPagoOut(BaseModel):
    """Respuesta del historial de estados de pago"""

    id: str
    orden_id: str
    estado_pago: str
    timestamp: datetime

    model_config = {"from_attributes": True}


# # ---------- Schemas de ItemOrden ----------


# class ProductoInfo(BaseModel):
#     """Representa los datos básicos de un producto desde el microservicio de productos"""

#     id: int
#     title: str
#     description: Optional[str] = None
#     picture_url: Optional[str] = None
#     quantity: int
#     price: float

#     model_config = {"from_attributes": True}


# class ItemOrdenCreate(BaseModel):
#     """Entrada para crear un ítem de la orden"""

#     producto: ProductoInfo

#     model_config = {"from_attributes": True}


# class ItemOrdenOut(BaseModel):
#     """Respuesta de un ítem ya almacenado"""

#     id_item_orden: str = Field(alias="id")
#     producto: ProductoInfo

#     model_config = {"from_attributes": True}


# # ---------- Schemas de Orden ----------


# class UsuarioInfo(BaseModel):
#     """Representa los datos del usuario desde el microservicio de usuarios"""

#     name: str
#     surname: str
#     email: str
#     area_code: str = "51"
#     phone_number: int = 999999999
#     identification_type: str = ""
#     identification_number: str = ""
#     address_zip_code: str = ""
#     address_street_name: str = ""
#     address_street_number: str = ""
#     installments: int = 6

#     model_config = {"from_attributes": True}


# class OrdenCreate(BaseModel):
#     """ "Entrada para crear una orden"""

#     estado_pago: str
#     total: Optional[float] = None
#     items: List[ItemOrdenCreate]
#     usuario_info: UsuarioInfo

#     model_config = {"from_attributes": True}

#     @model_validator(mode="before")
#     def calcular_total(cls, values):
#         """Funcion para calcular el total de la orden"""
#         items = values.get("items", [])
#         total = sum(
#             item["producto"]["quantity"] * item["producto"]["price"] for item in items
#         )
#         values["total"] = total
#         return values


# class OrdenOut(BaseModel):
#     """Respuesta de una orden"""

#     id_pago: str = Field(alias="id")
#     estado_pago: str
#     total: float
#     created_at: datetime
#     updated_at: Optional[datetime]
#     items: List[ItemOrdenOut]
#     usuario_info: UsuarioInfo

#     model_config = {"from_attributes": True}


# # ---------- Schemas de Historial de pago ----------


# class HistorialEstadoPagoOut(BaseModel):
#     """Respuesta del historial de pago"""

#     id: str
#     orden_id: str
#     estado_pago: str
#     timestamp: datetime

#     model_config = {"from_attributes": True}
