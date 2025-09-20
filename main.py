from fastapi import FastAPI, Depends, HTTPException
from fastapi.security import OAuth2PasswordRequestForm
from typing import List
from sqlalchemy.orm import Session
from sqlalchemy import func

import database, models, auth, schemas
from auth import get_db, authenticate_user, create_access_token, get_password_hash, require_admin, get_current_user
from schemas import Token, ItemCreate, Item, OrderCreate, OrderOut

app = FastAPI()
print("Open http://127.0.0.1:8000/docs")

database.init_db()

@app.post("/auth/user/signup", response_model=dict)
def signup(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    if db.query(models.User).filter(models.User.username == form.username).first():
        raise HTTPException(status_code=400, detail="Username taken")
    user = models.User(
        username=form.username,
        hashed_password=get_password_hash(form.password),
        role="user"
    )
    db.add(user)
    db.commit()
    db.refresh(user)
    return {"msg": "User created"}

@app.post("/auth/token", response_model=Token)
def login(form: OAuth2PasswordRequestForm = Depends(), db: Session = Depends(get_db)):
    user = authenticate_user(db, form.username, form.password)
    if not user:
        raise HTTPException(status_code=401, detail="Invalid credentials")
    token = create_access_token({"sub": user.username})
    return {"access_token": token, "token_type": "bearer"}

@app.post("/inventory/new", response_model=Item)
def add_item(item_in: ItemCreate, db: Session = Depends(get_db), admin=Depends(require_admin)):
    item = models.Item(**item_in.dict())
    db.add(item)
    db.commit()
    db.refresh(item)
    return item

@app.get("/shop/list", response_model=List[Item])
def list_items(db: Session = Depends(get_db)):
    return db.query(models.Item).all()

@app.post("/orders/new", response_model=OrderOut)
def create_order(order_in: OrderCreate, db: Session = Depends(get_db), user=Depends(get_current_user)):
    items = db.query(models.Item).filter(models.Item.id.in_(order_in.items)).all()
    if not items:
        raise HTTPException(status_code=400, detail="No valid items provided")
    total = sum(i.price for i in items)
    order = models.Order(user_id=user.id, total=total)
    db.add(order)
    db.commit()
    db.refresh(order)
    for it in items:
        oi = models.OrderItem(
            order_id=order.id,
            item_id=it.id,
            quantity=1,
            price=it.price
        )
        db.add(oi)
    db.commit()
    return {"order_id": order.id, "total": total}

@app.get("/inventory/list", response_model=List[Item])
def list_inventory(db: Session = Depends(get_db), admin=Depends(require_admin)):
    return db.query(models.Item).all()

@app.put("/inventory/update/{item_id}", response_model=Item) 
def update_item(item_id: int, item_update: ItemCreate, db: Session = Depends(get_db), admin=Depends(require_admin)):
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        raise HTTPException(404, "Item not found")
    for key, value in item_update.dict().items():
        setattr(item, key, value)
    db.commit()
    db.refresh(item)
    return item

@app.patch("/inventory/restock/{item_id}")
def restock_item(item_id: int, quantity: int, db: Session = Depends(get_db), admin=Depends(require_admin)):
    item = db.query(models.Item).filter(models.Item.id == item_id).first()
    if not item:
        raise HTTPException(404, "Item not found")
    item.quantity = quantity
    db.commit()
    return {"msg": "Item restocked"}

@app.get("/inventory/orders")
def view_orders(db: Session = Depends(get_db), admin=Depends(require_admin)):
    return db.query(models.Order).all()

@app.get("/inventory/revenue")
def get_revenue(db: Session = Depends(get_db), admin=Depends(require_admin)):
    total = db.query(func.sum(models.Order.total)).scalar() or 0
    return {"total_revenue": total}

@app.get("/shop/list", response_model=List[Item])
def list_items(category: str = None, search: str = None, db: Session = Depends(get_db)):
    query = db.query(models.Item)
    if category:
        query = query.filter(models.Item.description.contains(category))
    if search:
        query = query.filter(models.Item.name.contains(search))
    return query.all()

@app.get("/orders/past")
def past_orders(db: Session = Depends(get_db), user=Depends(get_current_user)):
    return db.query(models.Order).filter(models.Order.user_id == user.id).all()

