# Book-A-Meal API

The backend for Book-A-Meal. Customers order lunch from the menus local caterers publish. Caterers manage their meals, plan a weekly menu and work through orders on a live board.

The web client lives in a separate repository, [bookameal](https://github.com/mutebironald/bookameal).

## Features

- **Accounts with roles.** Customers and caterers sign up with email and password. Passwords are hashed and sessions use JWT bearer tokens.
- **Meals.** Each caterer has a private catalogue (name, price in UGX, description, photo URL).
- **Weekly menu.** A caterer picks which meals are on offer each weekday. Anyone can browse any day, but orders are taken only from *today's* menu, in the caterers' timezone.
- **Orders.** A cart can mix restaurants: it becomes one order per caterer, with each meal's name and price saved at order time. Statuses go `pending → preparing → ready → completed`. A caterer can cancel before an order is ready. A customer can cancel a pending order within 15 minutes.
- **Dashboard.** Today's revenue and orders by status, a 7-day revenue trend, and the best sellers of the last 30 days.
- **Errors.** Every error is JSON: `{"error": {"code", "message", "fields"}}`. Validation reports every bad field at once.

## Quick start

Requires Python 3.11 or newer.

```sh
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements-dev.txt
flask --app run seed          # optional: demo caterers, meals, menus and a week of orders
flask --app run run --port 5001
```

Port 5001 is used because macOS reserves 5000 for AirPlay Receiver.

Data goes to a local SQLite file (`bookameal.db`) unless `DATABASE_URL` is set. See [.env.example](.env.example) for all settings. Always set `SECRET_KEY` outside local development.

`flask --app run seed` prints the demo accounts it creates. All of them use the password `password123`.

## Tests

```sh
pytest --cov=api     # API tests, run against in-memory SQLite with a frozen clock
ruff check api tests
```

GitHub Actions runs both on every push ([.github/workflows/ci.yml](.github/workflows/ci.yml)).

## API

Base path: `/api/v1`. Send JSON. Authenticated routes need `Authorization: Bearer <token>`.

| Method | Path | Who | Description |
| --- | --- | --- | --- |
| POST | `/auth/signup` | anyone | `{name, email, password, role?, restaurant?}` → `{user, token}`. `role` is `customer` (default) or `caterer`; caterers must give `restaurant`. |
| POST | `/auth/login` | anyone | `{email, password}` → `{user, token}` |
| GET | `/auth/me` | signed in | The current user |
| GET | `/meals` | caterer | Your meals |
| POST | `/meals` | caterer | `{name, price, description?, image_url?}` |
| GET / PATCH / DELETE | `/meals/<id>` | caterer | Read, partly update or delete one of your meals |
| GET | `/menu?day=monday` | anyone | Every caterer's offer for a day (default: today), plus `today` and `orderable` |
| GET | `/menu/mine` | caterer | Your whole week, keyed by day |
| PUT | `/menu/mine/<day>` | caterer | `{meal_ids: [...]}` replaces that day's menu |
| POST | `/orders` | customer | `{items: [{menu_item_id, quantity}], note?}` → `{orders: [...]}` |
| GET | `/orders?status=pending,ready&date=today` | signed in | Your orders (customer) or orders placed with you (caterer) |
| GET | `/orders/<id>` | either party | One order |
| PATCH | `/orders/<id>` | either party | `{status}`, following the rules above |
| GET | `/dashboard` | caterer | Summary statistics |
| GET | `/health` | anyone | Liveness check |

## Deploying

The [Procfile](Procfile) runs the app with gunicorn: `gunicorn "api:create_app('production')"`. Set `SECRET_KEY`, `DATABASE_URL` (PostgreSQL needs a driver such as `psycopg[binary]`) and `CORS_ORIGINS`. To serve the client from the same origin, set `FRONTEND_DIST` to its built `dist/` folder.

## Project layout

```
api/
  __init__.py      app factory, blueprints, optional SPA serving
  config.py        settings from environment variables
  models.py        User, Meal, MenuItem, Order, OrderItem
  auth.py          JWT issue/verify, @login_required(role)
  validation.py    request validation that collects all field errors
  clock.py         timezone-aware "today" (tests can freeze it)
  seed.py          `flask seed` demo data
  routes/          auth, meals, menu, orders, dashboard
tests/             pytest suite
UI/                original static HTML mockups (unchanged)
```
