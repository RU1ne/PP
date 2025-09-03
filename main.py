from fastapi import FastAPI, HTTPException, Depends
from datetime import datetime
from sqlalchemy.ext.asyncio import create_async_engine, AsyncSession
from sqlalchemy.orm import sessionmaker, declarative_base
from sqlalchemy import Column, Integer, String, DateTime, select
from os import getenv
from typing import List
from pydantic import BaseModel
from dotenv import load_dotenv
load_dotenv()


class OrderCreate(BaseModel):
    customer_name: str
    product_name: str
    quantity: int
    price: float


class OrderResponse(OrderCreate):
    id: int
    created_at: datetime


Base = declarative_base()


class Order(Base):
    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, index=True)
    customer_name = Column(String, index=True)
    product_name = Column(String)
    quantity = Column(Integer)
    price = Column(Integer)  # храним цену в центах
    created_at = Column(DateTime, default=datetime.utcnow)


DATABASE_URL = getenv("POSTGRES_URL")

engine = create_async_engine(DATABASE_URL, echo=True)
async_session = sessionmaker(
    bind=engine,
    expire_on_commit=False,
    class_=AsyncSession
)


async def get_db() -> AsyncSession:
    async with async_session() as session:
        try:
            yield session
        except Exception:
            await session.rollback()
            raise
        finally:
            await session.close()


app = FastAPI()


@app.on_event("startup")
async def startup():
    async with engine.begin() as conn:
        await conn.run_sync(Base.metadata.create_all)

# =========================================================
#   API v1
# =========================================================

@app.get("/api/v1/order/get", response_model=List[OrderResponse])
async def order_get_all_v1(db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Order))
        orders = result.scalars().all()
        return orders
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.get("/api/v1/order/get/{id}", response_model=OrderResponse)
async def order_get_by_id_v1(id: int, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Order).where(Order.id == id))
        order = result.scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        return order
    except HTTPException:
        raise
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.post("/api/v1/order/create", response_model=OrderResponse)
async def order_create_v1(order_data: OrderCreate, db: AsyncSession = Depends(get_db)):
    try:
        price_in_cents = int(order_data.price * 100)
        order = Order(
            customer_name=order_data.customer_name,
            product_name=order_data.product_name,
            quantity=order_data.quantity,
            price=price_in_cents
        )
        db.add(order)
        await db.commit()
        await db.refresh(order)
        order.price = order.price / 100  # обратно в float
        return order
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")


@app.delete("/api/v1/order/delete/{id}")
async def order_delete_v1(id: int, db: AsyncSession = Depends(get_db)):
    try:
        result = await db.execute(select(Order).where(Order.id == id))
        order = result.scalar_one_or_none()
        if order is None:
            raise HTTPException(status_code=404, detail="Order not found")
        await db.delete(order)
        await db.commit()
        return {"message": f"Order {id} deleted successfully"}
    except HTTPException:
        raise
    except Exception as e:
        await db.rollback()
        raise HTTPException(status_code=500, detail=f"Database error: {str(e)}")

# =========================================================
#   API v2 
# =========================================================

@app.get("/api/v2/order/get", response_model=List[OrderResponse])
async def order_get_all_v2(db: AsyncSession = Depends(get_db)):
    return await order_get_all_v1(db)


@app.get("/api/v2/order/get/{id}", response_model=OrderResponse)
async def order_get_by_id_v2(id: int, db: AsyncSession = Depends(get_db)):
    return await order_get_by_id_v1(id, db)


@app.post("/api/v2/order/create", response_model=OrderResponse)
async def order_create_v2(order_data: OrderCreate, db: AsyncSession = Depends(get_db)):
    return await order_create_v1(order_data, db)


@app.delete("/api/v2/order/delete/{id}")
async def order_delete_v2(id: int, db: AsyncSession = Depends(get_db)):
    return await order_delete_v1(id, db)
