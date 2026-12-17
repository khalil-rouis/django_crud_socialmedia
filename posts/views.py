from django.db.models import Prefetch
from drf_spectacular.utils import extend_schema, inline_serializer
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from .models import Comment, Like, Post
from .serializers import CommentSerializer, PostSerializer


@extend_schema(tags=["Posts"])
class PostViewSet(
    mixins.CreateModelMixin,
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    viewsets.GenericViewSet,
):
    """
    list:     GET  /api/posts/                 — all posts with their comments and likes
    create:   POST /api/posts/                 — create a post (text and/or images)
    retrieve: GET  /api/posts/{id}/            — one post with its comments and likes
    comments: GET/POST /api/posts/{id}/comments/
    like:     POST /api/posts/{id}/like/       — toggle like / unlike
    """

    serializer_class = PostSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        return (
            Post.objects.select_related("author")
            .prefetch_related(
                "images",
                Prefetch("comments", queryset=Comment.objects.select_related("author")),
                Prefetch("likes", queryset=Like.objects.select_related("user")),
            )
        )

    def create(self, request, *args, **kwargs):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        post = serializer.save(author=request.user)
        # Re-read with prefetches so the response includes images, likes and comments.
        output = self.get_serializer(self.get_queryset().get(pk=post.pk))
        return Response(output.data, status=status.HTTP_201_CREATED)

    # ---- Comments -------------------------------------------------------

    @extend_schema(
        methods=["GET"],
        responses={200: CommentSerializer(many=True)},
        summary="List the comments of a post",
        tags=["Comments"],
    )
    @extend_schema(
        methods=["POST"],
        request=CommentSerializer,
        responses={201: CommentSerializer},
        summary="Add a comment to a post",
        tags=["Comments"],
    )
    @action(detail=True, methods=["get", "post"], url_path="comments", serializer_class=CommentSerializer)
    def comments(self, request, pk=None):
        post = self.get_object()

        if request.method == "POST":
            serializer = CommentSerializer(data=request.data, context=self.get_serializer_context())
            serializer.is_valid(raise_exception=True)
            serializer.save(post=post, author=request.user)
            return Response(serializer.data, status=status.HTTP_201_CREATED)

        queryset = post.comments.select_related("author").all()
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = CommentSerializer(page, many=True, context=self.get_serializer_context())
            return self.get_paginated_response(serializer.data)
        serializer = CommentSerializer(queryset, many=True, context=self.get_serializer_context())
        return Response(serializer.data)

    # ---- Likes ----------------------------------------------------------

    @extend_schema(
        request=None,
        responses={
            200: inline_serializer(
                name="LikeToggleResponse",
                fields={"liked": serializers.BooleanField(), "likes_count": serializers.IntegerField()},
            )
        },
        summary="Like or unlike a post (toggle)",
        tags=["Likes"],
    )
    @action(detail=True, methods=["post"], url_path="like")
    def like(self, request, pk=None):
        post = self.get_object()
        like, created = Like.objects.get_or_create(post=post, user=request.user)
        if not created:
            like.delete()
        # Count from the database: post.likes may hold a stale prefetched cache.
        return Response(
            {"liked": created, "likes_count": Like.objects.filter(post=post).count()},
            status=status.HTTP_200_OK,
        )
