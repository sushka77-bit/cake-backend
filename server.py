from fastapi import FastAPI, APIRouter, HTTPException
from dotenv import load_dotenv
from starlette.middleware.cors import CORSMiddleware
from motor.motor_asyncio import AsyncIOMotorClient
import os
import logging
from pathlib import Path
from pydantic import BaseModel, Field
from typing import List, Optional
from datetime import datetime
from bson import ObjectId

ROOT_DIR = Path(__file__).parent
load_dotenv(ROOT_DIR / '.env')

# MongoDB connection
mongo_url = os.environ.get('MONGO_URL', 'mongodb://localhost:27017')
client = AsyncIOMotorClient(mongo_url)
db = client[os.environ.get('DB_NAME', 'cake_inventory')]

# Create the main app
app = FastAPI()

# Create a router with the /api prefix
api_router = APIRouter(prefix="/api")

# Helper functions
def product_helper(product) -> dict:
    return {
        "id": str(product["_id"]),
        "name": product["name"],
        "unit": product["unit"],
        "price_per_unit": product["price_per_unit"],
        "created_at": product.get("created_at", "")
    }

def cake_helper(cake) -> dict:
    return {
        "id": str(cake["_id"]),
        "name": cake["name"],
        "ingredients": cake["ingredients"],
        "total_cost": cake["total_cost"],
        "created_at": cake.get("created_at", "")
    }

# Pydantic Models
class ProductCreate(BaseModel):
    name: str
    unit: str
    price_per_unit: float

class ProductUpdate(BaseModel):
    name: Optional[str] = None
    unit: Optional[str] = None
    price_per_unit: Optional[float] = None

class Product(BaseModel):
    id: str
    name: str
    unit: str
    price_per_unit: float
    created_at: str

class Ingredient(BaseModel):
    product_id: str
    product_name: str
    quantity: float
    unit: str
    price_per_unit: float
    subtotal: float

class CakeCreate(BaseModel):
    name: str
    ingredients: List[Ingredient]

class Cake(BaseModel):
    id: str
    name: str
    ingredients: List[Ingredient]
    total_cost: float
    created_at: str

# Product Routes
@api_router.get("/products", response_model=List[Product])
async def get_products():
    products = await db.products.find().sort("created_at", -1).to_list(1000)
    return [product_helper(product) for product in products]

@api_router.post("/products", response_model=Product)
async def create_product(product: ProductCreate):
    product_dict = product.dict()
    product_dict["created_at"] = datetime.utcnow().isoformat()
    
    result = await db.products.insert_one(product_dict)
    created_product = await db.products.find_one({"_id": result.inserted_id})
    
    return product_helper(created_product)

@api_router.put("/products/{product_id}", response_model=Product)
async def update_product(product_id: str, product: ProductUpdate):
    try:
        obj_id = ObjectId(product_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid product ID")
    
    update_data = {k: v for k, v in product.dict().items() if v is not None}
    
    if not update_data:
        raise HTTPException(status_code=400, detail="No fields to update")
    
    result = await db.products.update_one(
        {"_id": obj_id},
        {"$set": update_data}
    )
    
    if result.matched_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    
    updated_product = await db.products.find_one({"_id": obj_id})
    return product_helper(updated_product)

@api_router.delete("/products/{product_id}")
async def delete_product(product_id: str):
    try:
        obj_id = ObjectId(product_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid product ID")
    
    result = await db.products.delete_one({"_id": obj_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Product not found")
    
    return {"message": "Product deleted successfully"}

# Cake Routes
@api_router.get("/cakes", response_model=List[Cake])
async def get_cakes():
    cakes = await db.cakes.find().sort("created_at", -1).to_list(1000)
    return [cake_helper(cake) for cake in cakes]

@api_router.get("/cakes/{cake_id}", response_model=Cake)
async def get_cake(cake_id: str):
    try:
        obj_id = ObjectId(cake_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid cake ID")
    
    cake = await db.cakes.find_one({"_id": obj_id})
    
    if not cake:
        raise HTTPException(status_code=404, detail="Cake not found")
    
    return cake_helper(cake)

@api_router.post("/cakes", response_model=Cake)
async def create_cake(cake: CakeCreate):
    total_cost = sum(ingredient.subtotal for ingredient in cake.ingredients)
    
    cake_dict = cake.dict()
    cake_dict["total_cost"] = total_cost
    cake_dict["created_at"] = datetime.utcnow().isoformat()
    
    result = await db.cakes.insert_one(cake_dict)
    created_cake = await db.cakes.find_one({"_id": result.inserted_id})
    
    return cake_helper(created_cake)

@api_router.delete("/cakes/{cake_id}")
async def delete_cake(cake_id: str):
    try:
        obj_id = ObjectId(cake_id)
    except:
        raise HTTPException(status_code=400, detail="Invalid cake ID")
    
    result = await db.cakes.delete_one({"_id": obj_id})
    
    if result.deleted_count == 0:
        raise HTTPException(status_code=404, detail="Cake not found")
    
    return {"message": "Cake deleted successfully"}

# Include the router in the main app
app.include_router(api_router)

app.add_middleware(
    CORSMiddleware,
    allow_credentials=True,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

@app.on_event("shutdown")
async def shutdown_db_client():
    client.close()

if __name__ == "__main__":
    import uvicorn
    port = int(os.environ.get("PORT", 8001))
    uvicorn.run(app, host="0.0.0.0", port=port)