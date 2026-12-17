import io
import shutil
import tempfile

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from accounts.models import User

from .models import Like, Post

TEMP_MEDIA = tempfile.mkdtemp()


def make_image(name="test.png"):
    buf = io.BytesIO()
    Image.new("RGB", (20, 20), "red").save(buf, format="PNG")
    return SimpleUploadedFile(name, buf.getvalue(), content_type="image/png")


@override_settings(MEDIA_ROOT=TEMP_MEDIA)
class ApiTests(APITestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(TEMP_MEDIA, ignore_errors=True)

    def register(self, email="alice@example.com"):
        return self.client.post(
            "/api/auth/register/",
            {
                "first_name": "Alice", "last_name": "Smith", "email": email,
                "password": "Str0ngPass!word", "phone": "+21612345678", "address": "Tunis",
            },
            format="json",
        )

    def auth(self, email="alice@example.com"):
        res = self.register(email)
        self.client.credentials(HTTP_AUTHORIZATION=f"Bearer {res.data['tokens']['access']}")
        return User.objects.get(email=email)

    # ---- auth ----
    def test_register_and_login(self):
        res = self.register()
        self.assertEqual(res.status_code, 201)
        self.assertNotIn("password", res.data["user"])
        self.assertIn("access", res.data["tokens"])

        res = self.client.post("/api/auth/login/", {"email": "alice@example.com", "password": "Str0ngPass!word"}, format="json")
        self.assertEqual(res.status_code, 200)
        self.assertIn("access", res.data["tokens"])

    def test_register_duplicate_email(self):
        self.register()
        self.assertEqual(self.register().status_code, 400)

    def test_register_with_profile_picture(self):
        res = self.client.post(
            "/api/auth/register/",
            {"first_name": "Bob", "last_name": "Lee", "email": "bob@example.com",
             "password": "Str0ngPass!word", "profile_picture": make_image("me.png")},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201)
        self.assertTrue(res.data["user"]["profile_picture"])

    def test_login_wrong_password(self):
        self.register()
        res = self.client.post("/api/auth/login/", {"email": "alice@example.com", "password": "nope"}, format="json")
        self.assertEqual(res.status_code, 400)

    # ---- posts ----
    def test_posts_require_auth(self):
        self.assertEqual(self.client.get("/api/posts/").status_code, 401)
        self.assertEqual(self.client.post("/api/posts/", {"content": "x"}).status_code, 401)

    def test_create_text_post(self):
        user = self.auth()
        res = self.client.post("/api/posts/", {"content": "Hello world"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["author"]["id"], user.id)
        self.assertEqual(res.data["images"], [])

    def test_create_post_with_multiple_images(self):
        self.auth()
        res = self.client.post(
            "/api/posts/",
            {"content": "Pics", "uploaded_images": [make_image("a.png"), make_image("b.png"), make_image("c.png")]},
            format="multipart",
        )
        self.assertEqual(res.status_code, 201, res.data)
        self.assertEqual(len(res.data["images"]), 3)

    def test_create_image_only_post(self):
        self.auth()
        res = self.client.post("/api/posts/", {"uploaded_images": [make_image()]}, format="multipart")
        self.assertEqual(res.status_code, 201, res.data)

    def test_empty_post_rejected(self):
        self.auth()
        self.assertEqual(self.client.post("/api/posts/", {"content": "  "}, format="json").status_code, 400)

    def test_list_and_retrieve_include_comments_and_likes(self):
        self.auth()
        post_id = self.client.post("/api/posts/", {"content": "Hi"}, format="json").data["id"]
        self.client.post(f"/api/posts/{post_id}/comments/", {"content": "Nice"}, format="json")
        self.client.post(f"/api/posts/{post_id}/like/")

        res = self.client.get("/api/posts/")
        self.assertEqual(res.status_code, 200)
        post = res.data["results"][0]
        self.assertEqual(post["comments_count"], 1)
        self.assertEqual(post["likes_count"], 1)
        self.assertTrue(post["is_liked"])
        self.assertEqual(post["comments"][0]["content"], "Nice")

        res = self.client.get(f"/api/posts/{post_id}/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(len(res.data["likes"]), 1)

    def test_retrieve_missing_post(self):
        self.auth()
        self.assertEqual(self.client.get("/api/posts/999/").status_code, 404)

    # ---- comments ----
    def test_comments(self):
        self.auth()
        post_id = self.client.post("/api/posts/", {"content": "Hi"}, format="json").data["id"]
        res = self.client.post(f"/api/posts/{post_id}/comments/", {"content": "First!"}, format="json")
        self.assertEqual(res.status_code, 201)
        self.assertEqual(res.data["post"], post_id)
        self.assertEqual(self.client.post(f"/api/posts/{post_id}/comments/", {"content": ""}, format="json").status_code, 400)

        res = self.client.get(f"/api/posts/{post_id}/comments/")
        self.assertEqual(res.status_code, 200)
        self.assertEqual(res.data["count"], 1)

    # ---- likes ----
    def test_like_toggle_and_uniqueness(self):
        self.auth()
        post_id = self.client.post("/api/posts/", {"content": "Hi"}, format="json").data["id"]

        res = self.client.post(f"/api/posts/{post_id}/like/")
        self.assertEqual(res.data, {"liked": True, "likes_count": 1})
        res = self.client.post(f"/api/posts/{post_id}/like/")
        self.assertEqual(res.data, {"liked": False, "likes_count": 0})
        res = self.client.post(f"/api/posts/{post_id}/like/")
        self.assertEqual(Like.objects.filter(post_id=post_id).count(), 1)

    def test_two_users_like_same_post(self):
        self.auth("a@example.com")
        post_id = self.client.post("/api/posts/", {"content": "Hi"}, format="json").data["id"]
        self.client.post(f"/api/posts/{post_id}/like/")
        self.auth("b@example.com")
        res = self.client.post(f"/api/posts/{post_id}/like/")
        self.assertEqual(res.data["likes_count"], 2)
        self.assertEqual(Post.objects.get(pk=post_id).likes.count(), 2)
