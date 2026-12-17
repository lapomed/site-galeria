from django.test import SimpleTestCase, TestCase, override_settings
from django.urls import reverse

from core.models import HomeAboutBlock, HomeVideoSection

# A home carrega estáticos com hash (ManifestStaticFilesStorage/WhiteNoise), que
# exige o manifesto do collectstatic — ausente nos testes. Usamos o storage simples
# só para exercitar o render do template.
_PLAIN_STATIC = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}


class HomeVideoSectionEmbedSrcTests(SimpleTestCase):
    """embed_src normaliza links comuns de YouTube/Vimeo para o formato de incorporação."""

    def _embed(self, url):
        return HomeVideoSection(video_embed_url=url).embed_src

    def test_youtube_watch_url(self):
        self.assertEqual(
            self._embed("https://www.youtube.com/watch?v=dQw4w9WgXcQ"),
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        )

    def test_youtube_short_url(self):
        self.assertEqual(
            self._embed("https://youtu.be/dQw4w9WgXcQ"),
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        )

    def test_youtube_short_url_with_query(self):
        self.assertEqual(
            self._embed("https://youtu.be/dQw4w9WgXcQ?t=42"),
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        )

    def test_youtube_embed_url_unchanged(self):
        self.assertEqual(
            self._embed("https://www.youtube.com/embed/dQw4w9WgXcQ"),
            "https://www.youtube.com/embed/dQw4w9WgXcQ",
        )

    def test_vimeo_url(self):
        self.assertEqual(
            self._embed("https://vimeo.com/123456789"),
            "https://player.vimeo.com/video/123456789",
        )

    def test_vimeo_player_url_unchanged(self):
        self.assertEqual(
            self._embed("https://player.vimeo.com/video/123456789"),
            "https://player.vimeo.com/video/123456789",
        )

    def test_empty_url(self):
        self.assertEqual(self._embed(""), "")

    def test_unknown_url_returned_as_is(self):
        self.assertEqual(
            self._embed("https://example.com/meu-video.html"),
            "https://example.com/meu-video.html",
        )


@override_settings(STORAGES=_PLAIN_STATIC)
class HomeVideoSectionRenderTests(TestCase):
    """A home renderiza a seção de vídeo via banco e cai no fallback estático sem registro."""

    def test_home_without_section_uses_static_fallback(self):
        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "video/lapomed-institucional.mp4")

    def test_home_with_embed_section_renders_iframe(self):
        HomeVideoSection.objects.create(
            eyebrow="Levante em vídeo",
            title="Nosso laboratório",
            video_embed_url="https://youtu.be/dQw4w9WgXcQ",
            active=True,
        )
        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "https://www.youtube.com/embed/dQw4w9WgXcQ")
        self.assertContains(resp, "Nosso laboratório")


@override_settings(STORAGES=_PLAIN_STATIC)
class HomeAboutBlockRenderTests(TestCase):
    """Seção Quem Somos: usa o bloco do banco quando existe; senão, conteúdo padrão."""

    def test_home_without_block_uses_default_title(self):
        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Um laboratório da Universidade de São Paulo")

    def test_home_with_block_renders_custom_texts(self):
        HomeAboutBlock.objects.create(
            eyebrow="Quem somos",
            title="Titulo personalizado do bloco",
            content="Texto novo do laboratorio.",
            quote="Nossa citacao dourada.",
            active=True,
        )
        resp = self.client.get(reverse("home"))
        self.assertEqual(resp.status_code, 200)
        self.assertContains(resp, "Titulo personalizado do bloco")
        self.assertContains(resp, "Nossa citacao dourada.")
