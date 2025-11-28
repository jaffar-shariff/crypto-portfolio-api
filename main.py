from datetime import datetime
from typing import List, Optional, Dict

import httpx
from fastapi import FastAPI, Depends, HTTPException, status
from pydantic import BaseModel, Field
from sqlalchemy import (
    create_engine,
    Column,
    Integer,
    String,
    Float,
    DateTime,
    ForeignKey,
)
from sqlalchemy.orm import sessionmaker, declarative_base, relationship, Session

# ============================================
# Database setup
# ============================================

DATABASE_URL = "sqlite:///./crypto_portfolio.db"

engine = create_engine(
    DATABASE_URL, connect_args={"check_same_thread": False}
)

SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)
Base = declarative_base()


def get_db():
    """Dependency to get DB session"""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


# ============================================
# SQLAlchemy Models
# ============================================


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    email = Column(String(150), unique=True, index=True, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    portfolio_items = relationship(
        "PortfolioItem", back_populates="user", cascade="all, delete-orphan"
    )


class PortfolioItem(Base):
    __tablename__ = "portfolio_items"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    symbol = Column(String(20), nullable=False)  # e.g. BTC, ETH
    quantity = Column(Float, nullable=False)
    created_at = Column(DateTime, default=datetime.utcnow)

    user = relationship("User", back_populates="portfolio_items")


# Create tables
Base.metadata.create_all(bind=engine)

# ============================================
# Pydantic Schemas
# ============================================


class UserCreate(BaseModel):
    name: str = Field(..., example="Alice")
    email: str = Field(..., example="alice@example.com")


class UserRead(BaseModel):
    id: int
    name: str
    email: str
    created_at: datetime

    class Config:
        orm_mode = True


class PortfolioItemCreate(BaseModel):
    user_id: int = Field(..., example=1)
    symbol: str = Field(..., example="BTC")
    quantity: float = Field(..., example=0.5)


class PortfolioItemRead(BaseModel):
    id: int
    user_id: int
    symbol: str
    quantity: float
    created_at: datetime

    class Config:
        orm_mode = True


class PortfolioItemWithValue(BaseModel):
    symbol: str
    quantity: float
    price_usd: float
    value_usd: float


class PortfolioSummary(BaseModel):
    user_id: int
    items: List[PortfolioItemWithValue]
    total_value_usd: float


# ============================================
# Crypto price helper (CoinGecko)
# ============================================

# Simple symbol -> CoinGecko ID mapping for popular coins
COINGECKO_IDS: Dict[str, str] = {
    "BTC": "bitcoin",
    "ETH": "ethereum",
    "SOL": "solana",
    "BNB": "binancecoin",
    "XRP": "ripple",
    "ADA": "cardano",
}


async def get_crypto_price_usd(symbol: str) -> float:
    """
    Fetch current price in USD for a given symbol using CoinGecko.
    Supports only symbols defined in COINGECKO_IDS.
    """
    symbol = symbol.upper()
    if symbol not in COINGECKO_IDS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Symbol '{symbol}' is not supported. Try one of: {', '.join(COINGECKO_IDS.keys())}",
        )

    coin_id = COINGECKO_IDS[symbol]
    url = (
        f"https://api.coingecko.com/api/v3/simple/price"
        f"?ids={coin_id}&vs_currencies=usd"
    )

    async with httpx.AsyncClient(timeout=10) as client:
        resp = await client.get(url)
        if resp.status_code != 200:
            raise HTTPException(
                status_code=status.HTTP_502_BAD_GATEWAY,
                detail="Failed to fetch price from CoinGecko",
            )

        data = resp.json()
        try:
            return float(data[coin_id]["usd"])
        except Exception:
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail="Unexpected price format from CoinGecko",
            )


# ============================================
# FastAPI app
# ============================================

app = FastAPI(
    title="Crypto Portfolio Micro-SaaS API",
    description=(
        "Multi-user RESTful API to manage crypto portfolios and "
        "calculate live USD value using CoinGecko."
    ),
    version="1.0.0",
)


# ============================================
# User endpoints (SaaS: multi-tenant users)
# ============================================


@app.post(
    "/users",
    response_model=UserRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Users"],
)
def create_user(user: UserCreate, db: Session = Depends(get_db)):
    existing = db.query(User).filter(User.email == user.email).first()
    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="User with this email already exists.",
        )

    db_user = User(name=user.name, email=user.email)
    db.add(db_user)
    db.commit()
    db.refresh(db_user)
    return db_user


@app.get(
    "/users",
    response_model=List[UserRead],
    tags=["Users"],
)
def list_users(db: Session = Depends(get_db)):
    return db.query(User).all()


@app.get(
    "/users/{user_id}",
    response_model=UserRead,
    tags=["Users"],
)
def get_user(user_id: int, db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )
    return user


# ============================================
# Portfolio endpoints (ERP-style asset records)
# ============================================


@app.post(
    "/portfolio",
    response_model=PortfolioItemRead,
    status_code=status.HTTP_201_CREATED,
    tags=["Portfolio"],
)
def add_portfolio_item(
    item: PortfolioItemCreate, db: Session = Depends(get_db)
):
    # Ensure user exists
    user = db.query(User).filter(User.id == item.user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    db_item = PortfolioItem(
        user_id=item.user_id,
        symbol=item.symbol.upper(),
        quantity=item.quantity,
    )
    db.add(db_item)
    db.commit()
    db.refresh(db_item)
    return db_item


@app.get(
    "/portfolio/{user_id}",
    response_model=PortfolioSummary,
    tags=["Portfolio"],
)
async def get_user_portfolio(
    user_id: int, db: Session = Depends(get_db)
):
    # Make sure user exists
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="User not found.",
        )

    items = (
        db.query(PortfolioItem)
        .filter(PortfolioItem.user_id == user_id)
        .all()
    )
    if not items:
        return PortfolioSummary(
            user_id=user_id,
            items=[],
            total_value_usd=0.0,
        )

    portfolio_items_with_values: List[PortfolioItemWithValue] = []
    total_value = 0.0

    # Collect unique symbols to minimize API calls
    symbols = {item.symbol.upper() for item in items}
    price_cache: Dict[str, float] = {}

    for symbol in symbols:
        price_cache[symbol] = await get_crypto_price_usd(symbol)

    for item in items:
        symbol = item.symbol.upper()
        price_usd = price_cache.get(symbol, 0.0)
        value_usd = round(price_usd * item.quantity, 2)
        total_value += value_usd

        portfolio_items_with_values.append(
            PortfolioItemWithValue(
                symbol=symbol,
                quantity=item.quantity,
                price_usd=round(price_usd, 4),
                value_usd=value_usd,
            )
        )

    return PortfolioSummary(
        user_id=user_id,
        items=portfolio_items_with_values,
        total_value_usd=round(total_value, 2),
    )


@app.delete(
    "/portfolio/{item_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    tags=["Portfolio"],
)
def delete_portfolio_item(item_id: int, db: Session = Depends(get_db)):
    item = db.query(PortfolioItem).filter(PortfolioItem.id == item_id).first()
    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Portfolio item not found.",
        )

    db.delete(item)
    db.commit()
    return None


# ============================================
# Root endpoint
# ============================================


@app.get("/")
def root():
    return {
        "message": "Crypto Portfolio Micro-SaaS API is running",
        "docs": "/docs",
        "about": "Multi-user RESTful API for tracking crypto portfolios with live USD prices.",
    }
