# blog/utils.py

from bs4 import BeautifulSoup
from django.conf import settings
from .models import PostGallery

def assign_images_to_post(post):
    soup = BeautifulSoup(post.content, 'html.parser')
    image_urls = [img['src'] for img in soup.find_all('img') if img.get('src')]

    for url in image_urls:
        if settings.MEDIA_URL in url:
            relative_path = url.split(settings.MEDIA_URL)[-1]
            try:
                gallery_image = PostGallery.objects.get(image=relative_path, post__isnull=True)
                gallery_image.post = post
                gallery_image.save()
            except PostGallery.DoesNotExist:
                continue
