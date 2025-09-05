""" "Rutas del servicio de orden"""

from typing import List
from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy.orm import Session
from app.database import SessionLocal
from app.models import Orden
from app.schemas import ItemOrdenOut, OrdenCreate, OrdenOut
from app.crud import (
    cancel_order,
    create_order,
    delete_order,
    get_order,
    get_order_detail,
    get_order_items,
    get_order_stats,
    get_orders_by_user,
    list_orders_pag_users,
    get_orders_by_user_by_owner,
    update_order_status,
    update_payment_status,
)
from app.security.security import check_user_permission, is_admin
from app.security.auth import verify_token


router = APIRouter()


def get_db():
    """
    Crea y gestiona una sesión de base de datos para cada solicitud.
    Realiza commit, rollback en caso de error y cierra la sesión.
    """
    db = SessionLocal()
    try:
        yield db
        db.commit()
    except:
        db.rollback()
        raise
    finally:
        db.close()


@router.post("/", response_model=OrdenOut, status_code=status.HTTP_201_CREATED)
def crear_orden(
    orden: OrdenCreate,
    db: Session = Depends(get_db),
    user_data: dict = Depends(verify_token),
):
    """
    Crea una nueva orden si hay stock suficiente y publica un evento.
    """
    try:
        check_user_permission(user_data, identifier=orden.user_id, key="uid")

        return create_order(db, orden)
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e)) from e


@router.get("/mis-ordenes", response_model=list[OrdenOut])
def obtener_mis_ordenes(
    db: Session = Depends(get_db),
    user_data: dict = Depends(verify_token),
):
    uid = user_data.get("decoded_token", {}).get("uid")
    ordenes = get_orders_by_user_by_owner(db, uid)
    return ordenes


@router.get("/stats")
def estadisticas_ordenes(db: Session = Depends(get_db), 
                        #  user: dict = Depends(is_admin)
                         ):
    """
    Obtener estadísticas globales de las órdenes (totales, estados, etc.).
    """

    return get_order_stats(db)


@router.get("/all-orders-by-users", response_model=List[OrdenOut])
def listar_ordenes(
    skip: int = 0,
    limit: int = 10,
    db: Session = Depends(get_db),
    # user: dict = Depends(is_admin),
):
    """
    Obtener una lista paginada de todas las órdenes de usuarios.

    - **skip**: número de registros a omitir (paginación).
    - **limit**: número máximo de registros a devolver.
    """

    return list_orders_pag_users(db, skip=skip, limit=limit)


@router.get("/{order_id}", response_model=OrdenOut)
def obtener_orden(
    order_id: str,
    db: Session = Depends(get_db),
    user_data: dict = Depends(verify_token),
):
    """
    Obtiene una orden por su ID si pertenece al usuario autenticado.
    """
    orden = get_order(db, order_id)

    if not orden:
        raise HTTPException(status_code=404, detail="Orden no encontrada")

    check_user_permission(user_data, identifier=str(orden.user_id), key="uid")

    return orden


# TO ADMINS


@router.get("/details/{order_id}", response_model=OrdenOut)
def ver_orden(
    order_id: str, db: Session = Depends(get_db), 
    # user: dict = Depends(is_admin)
):
    """
    Obtener el detalle completo de una orden específica por su ID.
    """

    return get_order_detail(db, order_id)


@router.patch("/{order_id}/status", response_model=OrdenOut)
def actualizar_estado_orden(
    order_id: str,
    new_status: str,
    db: Session = Depends(get_db),
    # user: dict = Depends(is_admin),
):
    """
    Actualizar el **estado** de una orden específica.

    - **new_status**: nuevo estado de la orden.
    """

    return update_order_status(db, order_id, new_status)


@router.patch("/{order_id}/payment-status", response_model=OrdenOut)
def actualizar_estado_pago(
    order_id: str,
    new_status: str,
    db: Session = Depends(get_db),
    user: dict = Depends(is_admin),
):
    """
    Actualizar el **estado de pago** de una orden específica.

    - **new_status**: nuevo estado del pago.
    """

    return update_payment_status(db, order_id, new_status)


@router.get("/{order_id}/items", response_model=List[ItemOrdenOut])
def ver_items_orden(
    order_id: str, db: Session = Depends(get_db), user: dict = Depends(is_admin)
):
    """
    Obtener la lista de **ítems/productos** asociados a una orden específica.
    """

    return get_order_items(db, order_id)


@router.patch("/{order_id}/cancel", response_model=OrdenOut)
def cancelar_orden(
    order_id: str, db: Session = Depends(get_db), user: dict = Depends(is_admin)
):
    """
    Cancelar una orden específica por su ID.
    """

    return cancel_order(db, order_id)


@router.delete("/delete/{order_id}")
def eliminar_orden(
    order_id: str, db: Session = Depends(get_db), user: dict = Depends(is_admin)
):
    """
    Eliminar de forma permanente una orden específica por su ID.
    """

    return delete_order(db, order_id)


@router.get("/usuario/{user_id}", response_model=List[OrdenOut])
def ordenes_por_usuario(
    user_id: int, db: Session = Depends(get_db), user: dict = Depends(is_admin)
):
    """
    Obtener todas las órdenes asociadas a un **usuario específico**.

    - **user_id**: ID del usuario.
    """

    return get_orders_by_user(db, user_id)
