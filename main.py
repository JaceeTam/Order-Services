"""Archivo principal, Servicio API REST Order Service"""

from sqlalchemy import inspect
from fastapi import FastAPI
from app.database import engine
from app.routes import orders
from app.models import Base
from app.functions.logger import logger

inspector = inspect(engine)
tables = set(inspector.get_table_names())

for name, table in Base.metadata.tables.items():
    if name in tables:
        logger.info("La tabla '%s' ya existe. Se omite su creación.", name)
    else:
        logger.info("Creando la tabla '%s'...", name)
        table.create(bind=engine)

app = FastAPI(title="API de Servicio de orden", version="1.0.0")

app.include_router(
    orders.router,
    prefix="/order",
    tags=["Ordenes"],
    responses={404: {"description": "No encontrado"}},
)
