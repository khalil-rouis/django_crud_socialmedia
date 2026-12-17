# Social Media API — Django REST Framework

A simple social media backend: users register and log in, create posts with text and/or multiple images, comment on posts, and like/unlike them.

**Stack:** Python 3.10+, Django, Django REST Framework, Simple JWT (authentication), drf-spectacular (OpenAPI docs), Pillow (images), SQLite.

---

## 1. Setup

```bash
python -m venv venv
source venv/bin/activate          # Windows: venv\Scripts\activate
pip install -r requirements.txt

python manage.py migrate
python manage.py createsuperuser   # optional, for /admin/
python manage.py runserver
```

Run the tests:

```bash
python manage.py test
```

Open the app at **http://127.0.0.1:8000/** (it redirects to the frontend at `/app/`).

Interactive documentation (once the server is running):

| URL | What |
|---|---|
| http://127.0.0.1:8000/ | Web app (frontend) |
| http://127.0.0.1:8000/api/docs/ | Swagger UI — try every endpoint in the browser |
| http://127.0.0.1:8000/api/redoc/ | ReDoc reference |
| http://127.0.0.1:8000/api/schema/ | Raw OpenAPI 3 schema (YAML) |
| http://127.0.0.1:8000/admin/ | Django admin |

In Swagger, click **Authorize** and paste the `access` token returned by register/login.

---

## 2. Project structure

```
social_api/
├── config/              # settings, root URLs
├── accounts/            # custom User model, register & login
│   ├── models.py        # User (email login, profile_picture, phone, address)
│   ├── serializers.py
│   ├── views.py
│   └── urls.py
├── posts/               # posts, images, comments, likes
│   ├── models.py        # Post, PostImage, Comment, Like
│   ├── serializers.py
│   ├── views.py         # PostViewSet with comments/like actions
│   ├── urls.py
│   └── tests.py
├── frontend/            # web app: plain HTML + CSS, one small vanilla JS file
│   ├── login.html       # log in
│   ├── register.html    # sign up (with optional profile picture)
│   ├── index.html       # feed: create posts with photos, like, comment
│   ├── post.html        # one post with all its comments
│   ├── style.css
│   └── app.js           # API calls, JWT storage & refresh, rendering
├── media/               # uploaded files (created at runtime)
├── requirements.txt
└── manage.py
```

### Data model

| Model | Fields |
|---|---|
| **User** | `id`, `first_name`, `last_name`, `email` (unique, used to log in), `password` (hashed), `profile_picture`, `phone`, `address` |
| **Post** | `id`, `author` → User, `content`, `created_at` |
| **PostImage** | `id`, `post` → Post, `image` (a post has 0..10 images) |
| **Comment** | `id`, `post` → Post, `author` → User, `content`, `created_at` |
| **Like** | `id`, `post` → Post, `user` → User, `created_at` — unique on (`post`, `user`), so a user can like a post only once |

---

## 3. Authentication

The API uses **JWT**. Register or log in to get two tokens:

- `access` — valid 1 hour. Send it on every request:
  `Authorization: Bearer <access>`
- `refresh` — valid 7 days. Exchange it for a new access token at `POST /api/auth/token/refresh/`.

Every endpoint except register, login and token refresh requires a valid access token. Missing or invalid tokens return `401 Unauthorized`.

---

## 4. Endpoints

### Summary

| Method | Endpoint | Auth | Description |
|---|---|---|---|
| POST | `/api/auth/register/` | No | Register a new user |
| POST | `/api/auth/login/` | No | Log in an existing user |
| POST | `/api/auth/token/refresh/` | No | Get a new access token |
| POST | `/api/posts/` | Yes | Create a post |
| GET | `/api/posts/` | Yes | List all posts with their comments and likes |
| GET | `/api/posts/{id}/` | Yes | Get one post with its comments and likes |
| POST | `/api/posts/{id}/comments/` | Yes | Add a comment to a post |
| GET | `/api/posts/{id}/comments/` | Yes | List a post's comments |
| POST | `/api/posts/{id}/like/` | Yes | Like or unlike a post (toggle) |

---

### POST `/api/auth/register/`

Creates an account. Accepts JSON, or `multipart/form-data` when uploading a profile picture.

| Field | Type | Required |
|---|---|---|
| `first_name` | string | yes |
| `last_name` | string | yes |
| `email` | string (email, unique) | yes |
| `password` | string (Django password rules: 8+ chars, not too common, not all digits) | yes |
| `profile_picture` | image file | no |
| `phone` | string (max 20) | no |
| `address` | string (max 255) | no |

```bash
curl -X POST http://127.0.0.1:8000/api/auth/register/ \
  -F first_name=Alice -F last_name=Smith -F email=alice@example.com \
  -F password='Str0ngPass!word' -F phone=+21612345678 -F address=Tunis \
  -F profile_picture=@avatar.jpg
```

**201 Created**

```json
{
  "user": {
    "id": 1,
    "first_name": "Alice",
    "last_name": "Smith",
    "email": "alice@example.com",
    "profile_picture": "http://127.0.0.1:8000/media/profile_pictures/avatar.jpg",
    "phone": "+21612345678",
    "address": "Tunis"
  },
  "tokens": { "refresh": "eyJhbGciOi...", "access": "eyJhbGciOi..." }
}
```

**400 Bad Request** — e.g. `{"email": ["A user with this email already exists."]}` or password validation errors.

---

### POST `/api/auth/login/`

```json
{ "email": "alice@example.com", "password": "Str0ngPass!word" }
```

**200 OK** — same shape as register (`user` + `tokens`).
**400 Bad Request** — `{"non_field_errors": ["Invalid email or password."]}`

---

### POST `/api/auth/token/refresh/`

```json
{ "refresh": "eyJhbGciOi..." }
```

**200 OK** — `{"access": "eyJhbGciOi..."}`

---

### POST `/api/posts/`

Creates a post owned by the logged-in user. A post must have text, at least one image, or both. Use `multipart/form-data` to upload images; repeat the `uploaded_images` key once per file (max 10).

| Field | Type | Required |
|---|---|---|
| `content` | string | if no images |
| `uploaded_images` | image file, repeatable | if no content |

```bash
# Text only (JSON)
curl -X POST http://127.0.0.1:8000/api/posts/ \
  -H "Authorization: Bearer $ACCESS" -H "Content-Type: application/json" \
  -d '{"content": "Hello world"}'

# Text + several images
curl -X POST http://127.0.0.1:8000/api/posts/ \
  -H "Authorization: Bearer $ACCESS" \
  -F content="Weekend trip" \
  -F uploaded_images=@photo1.jpg -F uploaded_images=@photo2.jpg
```

**201 Created** — the full post object (see below).
**400 Bad Request** — `{"non_field_errors": ["A post needs text content, at least one image, or both."]}`

---

### GET `/api/posts/`

Returns all posts, newest first, paginated 10 per page (`?page=2`). Each post includes its images, likes and comments.

**200 OK**

```json
{
  "count": 1,
  "next": null,
  "previous": null,
  "results": [
    {
      "id": 1,
      "author": { "id": 1, "first_name": "Alice", "last_name": "Smith", "profile_picture": null },
      "content": "Weekend trip",
      "images": [
        { "id": 1, "image": "http://127.0.0.1:8000/media/post_images/photo1.jpg" },
        { "id": 2, "image": "http://127.0.0.1:8000/media/post_images/photo2.jpg" }
      ],
      "created_at": "2026-12-17T15:10:00Z",
      "likes_count": 1,
      "comments_count": 1,
      "is_liked": true,
      "likes": [
        { "id": 1, "user": { "id": 1, "first_name": "Alice", "last_name": "Smith", "profile_picture": null },
          "created_at": "2026-12-17T15:12:00Z" }
      ],
      "comments": [
        { "id": 1, "post": 1,
          "author": { "id": 2, "first_name": "Bob", "last_name": "Lee", "profile_picture": null },
          "content": "Nice!", "created_at": "2026-12-17T15:11:00Z" }
      ]
    }
  ]
}
```

`is_liked` tells whether the current user has liked the post.

---

### GET `/api/posts/{id}/`

Returns one post in the same shape as an item of the list above.
**404 Not Found** if the post doesn't exist.

---

### POST `/api/posts/{id}/comments/`

```json
{ "content": "Nice!" }
```

**201 Created**

```json
{
  "id": 1,
  "post": 1,
  "author": { "id": 2, "first_name": "Bob", "last_name": "Lee", "profile_picture": null },
  "content": "Nice!",
  "created_at": "2026-12-17T15:11:00Z"
}
```

**400 Bad Request** — empty content. **404 Not Found** — unknown post.

---

### GET `/api/posts/{id}/comments/`

All comments of a post, oldest first, paginated (`count`, `next`, `previous`, `results`).

---

### POST `/api/posts/{id}/like/`

No body. If the current user hasn't liked the post, it is liked; if they have, the like is removed. The database enforces one like per user per post.

**200 OK**

```json
{ "liked": true, "likes_count": 3 }
```

`liked: false` means the post was just unliked.

---

## 5. Error format

DRF's standard format is used throughout:

| Status | Meaning | Example body |
|---|---|---|
| 400 | Validation error | `{"field": ["message"]}` or `{"non_field_errors": ["message"]}` |
| 401 | Missing/invalid/expired token | `{"detail": "Authentication credentials were not provided."}` |
| 404 | Resource not found | `{"detail": "No Post matches the given query."}` |
| 405 | Method not allowed | `{"detail": "Method \"DELETE\" not allowed."}` |

---

## 6. Frontend

The web app in `frontend/` uses no framework or build step. Django serves it at `/app/`, on the same origin as the API, so no CORS setup is needed. JavaScript is used only to call the API: it stores the JWT tokens in `localStorage`, attaches the access token to each request, and refreshes it automatically when it expires.

To host the frontend elsewhere (Netlify, Nginx…), set `API` at the top of `app.js` to the full API URL and add CORS to the backend with `django-cors-headers`.

## 7. Notes for production

- Move `SECRET_KEY` to an environment variable and set `DEBUG = False` and `ALLOWED_HOSTS`.
- Serve `media/` from a web server or object storage (S3, etc.) instead of Django.
- Swap SQLite for PostgreSQL.
- Serve `frontend/` from a web server or CDN rather than through Django.
