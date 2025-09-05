"""Función para la construcción de items"""

import os
from typing import Optional
import requests
from fastapi import HTTPException
from requests import HTTPError, RequestException
from app.schemas import ItemOrdenCreate, SnapshotProducto
from app.functions.logger import logger

PRODUCT_SERVICE_URL = os.getenv("PRODUCT_SERVICE_URL")


def build_item_from_variant(
    variante_id: int, quantity: int
) -> Optional[ItemOrdenCreate]:
    """
    Construye un ItemOrdenCreate a partir de la variante y el producto asociados.
    Realiza llamadas a los microservicios de variantes y productos,
    valida stock y monta el snapshot completo.
    """

    try:

        # 1. Obtener variante
        resp_var = requests.get(
            f"{PRODUCT_SERVICE_URL}/variants/{variante_id}",
            timeout=5,
        )
        resp_var.raise_for_status()
        variante = resp_var.json()

        stock = variante.get("stock_variante_producto")

        if stock is None or stock < quantity:
            raise HTTPException(
                status_code=400,
                detail=f"Stock insuficiente para variante {variante_id}: {stock or 'desconocido'} disponible",
            )

        producto_id = variante.get("producto_id")

        if producto_id is None:
            logger.warning("❌ Variante %s no tiene producto_id", variante_id)
            raise HTTPException(
                status_code=500,
                detail=f"Variante {variante_id} sin producto asociado",
            )

        # 2. Obtener producto asociado
        resp_prod = requests.get(
            f"{PRODUCT_SERVICE_URL}/products/{producto_id}",
            timeout=5,
        )
        try:
            resp_prod.raise_for_status()
        except HTTPError as exc:
            if resp_prod.status_code == 404:
                raise HTTPException(
                    status_code=404, detail=f"Producto {producto_id} no encontrado"
                ) from exc
            raise

        producto = resp_prod.json()

        # 3. Construir snapshot y item
        snapshot = SnapshotProducto(
            title=producto.get("nombre_producto", ""),
            description=producto.get("descripcion_producto", ""),
            picture_url=producto.get("imagen_url_producto", ""),
            quantity=quantity,
            price=float(producto.get("precio_producto", 0)),
        )

        item = ItemOrdenCreate(
            producto_id=producto_id,
            variante_id=variante_id,
            quantity=quantity,
            unit_price=snapshot.price,
            subtotal=quantity * snapshot.price,
            snapshot=snapshot,
        )

        logger.info(
            "Item construido desde variante %s + producto %s",
            variante_id,
            producto_id,
        )
        return item

    except RequestException as e:
        logger.error(
            "Error de red al obtener datos para variante %s: %s", variante_id, e
        )
        return None
