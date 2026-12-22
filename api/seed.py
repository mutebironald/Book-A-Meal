"""`flask --app run seed` fills the database with demo caterers, meals, menus and orders."""
import random
from datetime import timedelta

import click
from sqlalchemy import select

from .extensions import db
from .models import DAYS, Meal, MenuItem, Order, OrderItem, User, utcnow

DEMO_PASSWORD = "password123"

CATERERS = [
    {
        "name": "Amina", "email": "amina@example.com", "restaurant": "Mama Amina's Kitchen",
        "meals": [
            ("Luwombo chicken", 18000, "Chicken stewed in banana leaves with groundnut sauce."),
            ("Matooke & beef stew", 12000, "Steamed matooke with slow-cooked beef."),
            ("Pilau rice", 10000, "Spiced rice with tender goat meat."),
            ("Beans & posho", 6000, "Kidney beans with fresh posho."),
            ("Fresh passion juice", 3000, "Cold-pressed passion fruit juice."),
        ],
    },
    {
        "name": "David", "email": "david@example.com", "restaurant": "Kampala Grill House",
        "meals": [
            ("Rolex", 4000, "Chapati rolled with a vegetable omelette."),
            ("Grilled tilapia", 25000, "Whole tilapia, grilled, with chips or kachumbari."),
            ("Goat muchomo", 15000, "Charcoal-grilled goat skewers."),
            ("Veggie samosas (3)", 3000, "Crispy pastries with spiced peas and potato."),
        ],
    },
]


def seed_demo(reset=False):
    if reset:
        db.drop_all()
        db.create_all()
    if db.session.scalar(select(User).where(User.email == "customer@example.com")):
        return False

    rng = random.Random(42)
    customer = User(name="Grace", email="customer@example.com", role="customer")
    customer.set_password(DEMO_PASSWORD)
    db.session.add(customer)

    all_meals = []
    for spec in CATERERS:
        caterer = User(name=spec["name"], email=spec["email"], role="caterer",
                       restaurant=spec["restaurant"])
        caterer.set_password(DEMO_PASSWORD)
        db.session.add(caterer)
        for name, price, description in spec["meals"]:
            meal = Meal(caterer=caterer, name=name, price=price, description=description)
            db.session.add(meal)
            all_meals.append(meal)
            # Each meal is on the menu on most days.
            for day in DAYS:
                if rng.random() < 0.75:
                    db.session.add(MenuItem(meal=meal, day=day))
    db.session.flush()

    # A week of order history so the caterer dashboard has something to show.
    now = utcnow()
    for days_ago in range(7):
        for _ in range(rng.randint(2, 6)):
            meal = rng.choice(all_meals)
            qty = rng.randint(1, 3)
            created = now - timedelta(days=days_ago, minutes=rng.randint(30, 600))
            status = "completed" if days_ago else rng.choice(["pending", "preparing", "ready"])
            order = Order(customer=customer, caterer=meal.caterer, status=status,
                          total=meal.price * qty, created_at=created, updated_at=created)
            order.items.append(OrderItem(meal_id=meal.id, meal_name=meal.name,
                                         unit_price=meal.price, quantity=qty))
            db.session.add(order)
    db.session.commit()
    return True


def register_cli(app):
    @app.cli.command("seed")
    @click.option("--reset", is_flag=True, help="Drop all tables first.")
    def seed_command(reset):
        """Load demo data."""
        if seed_demo(reset=reset):
            click.echo("Demo data loaded. Every demo account uses the password "
                       f"'{DEMO_PASSWORD}':")
            click.echo("  customer:  customer@example.com")
            for spec in CATERERS:
                click.echo(f"  caterer:   {spec['email']}  ({spec['restaurant']})")
        else:
            click.echo("Demo data already present (use --reset to start over).")
