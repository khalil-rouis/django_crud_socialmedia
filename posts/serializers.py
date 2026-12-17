from rest_framework import serializers

from accounts.serializers import AuthorSerializer

from .models import Comment, Like, Post, PostImage

MAX_IMAGES_PER_POST = 10


class PostImageSerializer(serializers.ModelSerializer):
    class Meta:
        model = PostImage
        fields = ["id", "image"]


class CommentSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)

    class Meta:
        model = Comment
        fields = ["id", "post", "author", "content", "created_at"]
        read_only_fields = ["id", "post", "author", "created_at"]

    def validate_content(self, value):
        if not value.strip():
            raise serializers.ValidationError("Comment cannot be empty.")
        return value


class LikeSerializer(serializers.ModelSerializer):
    user = AuthorSerializer(read_only=True)

    class Meta:
        model = Like
        fields = ["id", "user", "created_at"]


class PostSerializer(serializers.ModelSerializer):
    author = AuthorSerializer(read_only=True)
    images = PostImageSerializer(many=True, read_only=True)
    uploaded_images = serializers.ListField(
        child=serializers.ImageField(),
        write_only=True,
        required=False,
        help_text="Send one or several files under the 'uploaded_images' key (multipart/form-data).",
    )
    comments = CommentSerializer(many=True, read_only=True)
    likes = LikeSerializer(many=True, read_only=True)
    likes_count = serializers.SerializerMethodField()
    comments_count = serializers.SerializerMethodField()
    is_liked = serializers.SerializerMethodField()

    class Meta:
        model = Post
        fields = [
            "id", "author", "content", "images", "uploaded_images", "created_at",
            "likes_count", "comments_count", "is_liked", "likes", "comments",
        ]
        read_only_fields = ["id", "author", "created_at"]

    # len(.all()) reuses the prefetched rows instead of running one COUNT query per post.
    def get_likes_count(self, obj) -> int:
        return len(obj.likes.all())

    def get_comments_count(self, obj) -> int:
        return len(obj.comments.all())

    def get_is_liked(self, obj) -> bool:
        request = self.context.get("request")
        if not request or not request.user.is_authenticated:
            return False
        return any(like.user_id == request.user.id for like in obj.likes.all())

    def validate_uploaded_images(self, value):
        if len(value) > MAX_IMAGES_PER_POST:
            raise serializers.ValidationError(f"A post can have at most {MAX_IMAGES_PER_POST} images.")
        return value

    def validate(self, attrs):
        content = attrs.get("content", "").strip()
        images = attrs.get("uploaded_images", [])
        if not content and not images:
            raise serializers.ValidationError("A post needs text content, at least one image, or both.")
        return attrs

    def create(self, validated_data):
        images = validated_data.pop("uploaded_images", [])
        post = Post.objects.create(**validated_data)
        PostImage.objects.bulk_create([PostImage(post=post, image=img) for img in images])
        return post
