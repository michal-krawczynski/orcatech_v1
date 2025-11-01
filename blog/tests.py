from django.urls import reverse
from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase, APIClient
from .models import Category, Tag, Post, Comment, PostGallery
from .serializers import (
    CategorySerializer,
    TagSerializer,
    PostSerializer,
    CommentSerializer,
    PostGallerySerializer
)
import tempfile
from django.core.files.uploadedfile import SimpleUploadedFile
from PIL import Image
import io

User = get_user_model()

def create_test_image():
    """Helper function to create a test image."""
    image = Image.new('RGB', (100, 100), color='red')
    tmp_file = io.BytesIO()
    image.save(tmp_file, format='JPEG')
    tmp_file.seek(0)
    return SimpleUploadedFile('test.jpg', tmp_file.read(), content_type='image/jpeg')

class CategoryModelTestCase(APITestCase):
    def setUp(self):
        self.category = Category.objects.create(name='Web Development', description='All about web development.')

    def test_category_str(self):
        """Testowanie reprezentacji stringowej modelu Category."""
        self.assertEqual(str(self.category), 'Web Development')

class TagModelTestCase(APITestCase):
    def setUp(self):
        self.tag = Tag.objects.create(name='Django')

    def test_tag_str(self):
        """Testowanie reprezentacji stringowej modelu Tag."""
        self.assertEqual(str(self.tag), 'Django')

class PostAPITestCase(APITestCase):
    def setUp(self):
        # Tworzenie użytkowników
        self.user = User.objects.create_user(username='testuser', password='testpass123')
        self.client = APIClient()

        # Tworzenie kategorii i tagów
        self.category = Category.objects.create(name='Web Development', description='All about web development.')
        self.tag = Tag.objects.create(name='Django')

        # Tworzenie posta
        self.post = Post.objects.create(
            title='Test Post',
            content='This is a test blog post.',
            author=self.user,
            main_image=create_test_image()
        )
        self.post.categories.add(self.category)
        self.post.tags.add(self.tag)

        # Tworzenie galerii zdjęć
        self.gallery_image = PostGallery.objects.create(
            post=self.post,
            image=create_test_image(),
            caption='Test Gallery Image'
        )

        # Tworzenie komentarzy
        self.comment = Comment.objects.create(
            post=self.post,
            author=self.user,
            content='This is a test comment.'
        )

    def test_post_list(self):
        """Testowanie listy postów z limitem."""
        url = reverse('post-list-create')
        response = self.client.get(url, {'limit': 1})
        posts = Post.objects.all().order_by('-created_at')[:1]
        serializer = PostSerializer(posts, many=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_post_detail(self):
        """Testowanie szczegółów posta."""
        url = reverse('post-detail', args=[self.post.id])
        response = self.client.get(url)
        post = Post.objects.get(id=self.post.id)
        serializer = PostSerializer(post)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_post_create_unauthenticated(self):
        """Testowanie tworzenia posta bez uwierzytelnienia."""
        url = reverse('post-list-create')
        data = {
            'title': 'New Post',
            'content': 'Content for new post.',
            'tags': ['Python'],
            'categories': ['Software Development'],
            'main_image': create_test_image()
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_post_create_authenticated(self):
        """Testowanie tworzenia posta z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('post-list-create')
        data = {
            'title': 'New Post',
            'content': 'Content for new post.',
            'tags': ['Python'],
            'categories': ['Software Development'],
            'main_image': create_test_image()
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Post.objects.count(), 2)
        new_post = Post.objects.get(id=response.data['id'])
        self.assertEqual(new_post.author, self.user)
        self.assertEqual(new_post.tags.first().name, 'Python')
        self.assertEqual(new_post.categories.first().name, 'Software Development')

    def test_post_update_unauthenticated(self):
        """Testowanie aktualizacji posta bez uwierzytelnienia."""
        url = reverse('post-detail', args=[self.post.id])
        data = {
            'title': 'Updated Post',
            'content': 'Updated content.',
            'tags': ['Django'],
            'categories': ['Web Development']
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_post_update_authenticated(self):
        """Testowanie aktualizacji posta z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('post-detail', args=[self.post.id])
        data = {
            'title': 'Updated Post',
            'content': 'Updated content.',
            'tags': ['Django', 'REST'],
            'categories': ['Web Development', 'API']
        }
        response = self.client.put(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.post.refresh_from_db()
        self.assertEqual(self.post.title, 'Updated Post')
        self.assertIn('REST', [tag.name for tag in self.post.tags.all()])
        self.assertIn('API', [category.name for category in self.post.categories.all()])

    def test_post_delete_unauthenticated(self):
        """Testowanie usuwania posta bez uwierzytelnienia."""
        url = reverse('post-detail', args=[self.post.id])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_post_delete_authenticated(self):
        """Testowanie usuwania posta z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('post-detail', args=[self.post.id])
        response = self.client.delete(url)
        self.assertEqual(response.status_code, status.HTTP_204_NO_CONTENT)
        self.assertEqual(Post.objects.count(), 0)

    def test_comment_create_unauthenticated(self):
        """Testowanie tworzenia komentarza bez uwierzytelnienia."""
        url = reverse('comment-create', args=[self.post.id])
        data = {
            'content': 'Unauthenticated comment.'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_comment_create_authenticated(self):
        """Testowanie tworzenia komentarza z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('comment-create', args=[self.post.id])
        data = {
            'content': 'Authenticated comment.'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(Comment.objects.count(), 2)
        new_comment = Comment.objects.get(id=response.data['id'])
        self.assertEqual(new_comment.author, self.user)
        self.assertEqual(new_comment.post, self.post)

    def test_comment_create_invalid_post(self):
        """Testowanie tworzenia komentarza do nieistniejącego posta."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('comment-create', args=[999])  # Nieistniejący ID
        data = {
            'content': 'Comment for non-existent post.'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('post', response.data)

    def test_post_gallery_list(self):
        """Testowanie listy galerii posta."""
        url = reverse('post-gallery')
        response = self.client.get(url)
        gallery_images = PostGallery.objects.all()
        serializer = PostGallerySerializer(gallery_images, many=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_post_gallery_create_unauthenticated(self):
        """Testowanie dodawania zdjęcia do galerii bez uwierzytelnienia."""
        url = reverse('post-gallery')
        data = {
            'post': self.post.id,
            'image': create_test_image(),
            'caption': 'Unauthenticated Gallery Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_401_UNAUTHORIZED)

    def test_post_gallery_create_authenticated(self):
        """Testowanie dodawania zdjęcia do galerii z uwierzytelnieniem."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('post-gallery')
        data = {
            'post': self.post.id,
            'image': create_test_image(),
            'caption': 'Authenticated Gallery Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(PostGallery.objects.count(), 2)
        new_gallery_image = PostGallery.objects.get(id=response.data['id'])
        self.assertEqual(new_gallery_image.post, self.post)
        self.assertEqual(new_gallery_image.caption, 'Authenticated Gallery Image')

    def test_post_gallery_create_invalid_post(self):
        """Testowanie dodawania zdjęcia do nieistniejącego posta w galerii."""
        self.client.login(username='testuser', password='testpass123')
        url = reverse('post-gallery')
        data = {
            'post': 999,  # Nieistniejące ID
            'image': create_test_image(),
            'caption': 'Invalid Post Gallery Image'
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn('post', response.data)

    def test_category_list(self):
        """Testowanie listy kategorii."""
        url = reverse('category-list')
        response = self.client.get(url)
        categories = Category.objects.all()
        serializer = CategorySerializer(categories, many=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_tag_list(self):
        """Testowanie listy tagów."""
        url = reverse('tag-list')
        response = self.client.get(url)
        tags = Tag.objects.all()
        serializer = TagSerializer(tags, many=True)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data, serializer.data)

    def test_post_str(self):
        """Testowanie reprezentacji stringowej modelu Post."""
        self.assertEqual(str(self.post), 'Test Post')

    def test_comment_str(self):
        """Testowanie reprezentacji stringowej modelu Comment."""
        expected_str = f'Comment by {self.user} on {self.post}'
        self.assertEqual(str(self.comment), expected_str)

    def test_post_gallery_str(self):
        """Testowanie reprezentacji stringowej modelu PostGallery."""
        expected_str = f'Image for {self.post.title}'
        self.assertEqual(str(self.gallery_image), expected_str)

class PostSerializerTestCase(APITestCase):
    def setUp(self):
        self.user = User.objects.create_user(username='serializeruser', password='testpass123')
        self.category = Category.objects.create(name='Mobile Development', description='All about mobile development.')
        self.tag = Tag.objects.create(name='Flutter')

    def test_post_serializer_create(self):
        """Testowanie tworzenia posta za pomocą serializer."""
        post_data = {
            'title': 'Serializer Post',
            'content': 'Content created via serializer.',
            'tags': ['Flutter', 'Dart'],
            'categories': ['Mobile Development']
        }
        serializer = PostSerializer(data=post_data)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        post = serializer.save(author=self.user)
        self.assertEqual(post.title, 'Serializer Post')
        self.assertEqual(post.author, self.user)
        self.assertIn(self.category, post.categories.all())
        self.assertTrue(Tag.objects.filter(name='Dart').exists())
        self.assertIn(self.tag, post.tags.all())

    def test_post_serializer_update(self):
        """Testowanie aktualizacji posta za pomocą serializer."""
        post = Post.objects.create(
            title='Original Title',
            content='Original content.',
            author=self.user
        )
        post.categories.add(self.category)
        post.tags.add(self.tag)

        update_data = {
            'title': 'Updated Title',
            'content': 'Updated content.',
            'tags': ['Django', 'REST'],
            'categories': ['Web Development']
        }
        serializer = PostSerializer(post, data=update_data, partial=True)
        self.assertTrue(serializer.is_valid(), serializer.errors)
        updated_post = serializer.save()
        self.assertEqual(updated_post.title, 'Updated Title')
        self.assertEqual(updated_post.content, 'Updated content.')
        self.assertFalse(post.tags.filter(name='Flutter').exists())
        self.assertTrue(Tag.objects.filter(name='Django').exists())
        self.assertTrue(Tag.objects.filter(name='REST').exists())
        self.assertTrue(Category.objects.filter(name='Web Development').exists())
        self.assertFalse(post.categories.filter(name='Mobile Development').exists())

    def test_post_serializer_representation(self):
        """Testowanie reprezentacji posta przez serializer."""
        post = Post.objects.create(
            title='Representation Post',
            content='Content for representation test.',
            author=self.user
        )
        post.categories.add(self.category)
        post.tags.add(self.tag)
        serializer = PostSerializer(post)
        data = serializer.data
        self.assertEqual(data['title'], 'Representation Post')
        self.assertEqual(data['author'], self.user.get_full_name())
        self.assertIn('Flutter', data['tags'])
        self.assertIn('Mobile Development', data['categories'])

    def test_post_serializer_invalid_data(self):
        """Testowanie serializer z nieprawidłowymi danymi."""
        post_data = {
            'title': '',  # Pusty tytuł
            'content': 'Content without a title.',
            'tags': ['Invalid Tag'],
            'categories': ['Invalid Category']
        }
        serializer = PostSerializer(data=post_data)
        self.assertFalse(serializer.is_valid())
        self.assertIn('title', serializer.errors)

