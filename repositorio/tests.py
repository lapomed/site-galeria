import json
from unittest import mock

from django.contrib.auth.models import User
from django.test import TestCase, override_settings
from django.urls import reverse

from intranet.models import IntranetAccess
from .models import RepoFolder, RepoFile, MetadataTemplate


@override_settings(
    B2_ENDPOINT="https://s3.example.com", B2_REGION="us-west-004",
    B2_KEY_ID="k", B2_APP_KEY="s", B2_BUCKET="bucket",
)
class RepositorioTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.manager = User.objects.create_user("gestor", password="x")
        IntranetAccess.objects.create(user=cls.manager, is_manager=True)

        cls.member = User.objects.create_user("colab", password="x")
        IntranetAccess.objects.create(user=cls.member, menu_repositorio=True)

        cls.outsider = User.objects.create_user("fora", password="x")
        IntranetAccess.objects.create(user=cls.outsider, menu_repositorio=False)

    # --- permissão ---
    def test_requires_menu_permission(self):
        self.client.force_login(self.outsider)
        self.assertEqual(self.client.get(reverse("repositorio:index")).status_code, 403)
        self.client.force_login(self.member)
        self.assertEqual(self.client.get(reverse("repositorio:index")).status_code, 200)

    # --- pastas ---
    def test_folder_crud(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("repositorio:folder_create"), {"name": "Cerâmica"})
        f = RepoFolder.objects.get(name="Cerâmica")
        self.client.post(reverse("repositorio:folder_rename", args=[f.pk]), {"name": "Lítico"})
        f.refresh_from_db()
        self.assertEqual(f.name, "Lítico")
        self.client.post(reverse("repositorio:folder_delete", args=[f.pk]))
        self.assertFalse(RepoFolder.objects.filter(pk=f.pk).exists())

    def test_folder_delete_blocked_when_not_empty(self):
        self.client.force_login(self.manager)
        parent = RepoFolder.objects.create(name="pai")
        RepoFolder.objects.create(name="filho", parent=parent)
        self.client.post(reverse("repositorio:folder_delete", args=[parent.pk]))
        self.assertTrue(RepoFolder.objects.filter(pk=parent.pk).exists())

    # --- upload multipart (B2 mockado) ---
    @mock.patch("repositorio.services.create_multipart", return_value="UPID")
    def test_upload_init_creates_file(self, m_create):
        self.client.force_login(self.member)
        r = self.client.post(
            reverse("repositorio:upload_init"),
            data=json.dumps({"filename": "modelo.glb", "name": "Engenho",
                             "content_type": "model/gltf-binary", "size": 12345}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 200)
        body = r.json()
        self.assertTrue(body["ok"] and body["upload_id"] == "UPID")
        obj = RepoFile.objects.get(pk=body["file_id"])
        self.assertEqual(obj.status, "uploading")
        m_create.assert_called_once()

    @mock.patch("repositorio.services.sign_part", return_value="https://b2/signed")
    def test_upload_sign(self, m_sign):
        self.client.force_login(self.member)
        obj = RepoFile.objects.create(name="x", object_key="repo/a/x", status="uploading")
        r = self.client.post(
            reverse("repositorio:upload_sign"),
            data=json.dumps({"file_id": obj.pk, "upload_id": "U", "key": "ignored",
                             "part_number": 1}),
            content_type="application/json",
        )
        self.assertEqual(r.json()["url"], "https://b2/signed")
        # deve assinar com a chave guardada, não a enviada pelo cliente
        m_sign.assert_called_once_with("repo/a/x", "U", 1)

    @mock.patch("repositorio.services.head_size", return_value=999)
    @mock.patch("repositorio.services.complete_multipart")
    def test_upload_complete_marks_ready(self, m_complete, m_head):
        self.client.force_login(self.member)
        obj = RepoFile.objects.create(name="x", object_key="repo/a/x", status="uploading")
        r = self.client.post(
            reverse("repositorio:upload_complete"),
            data=json.dumps({"file_id": obj.pk, "upload_id": "U",
                             "parts": [{"PartNumber": 1, "ETag": "etag"}]}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 200)
        obj.refresh_from_db()
        self.assertEqual(obj.status, "ready")
        self.assertEqual(obj.size, 999)

    @override_settings(B2_ENDPOINT="", B2_KEY_ID="", B2_APP_KEY="", B2_BUCKET="")
    def test_upload_init_503_when_not_configured(self):
        self.client.force_login(self.member)
        r = self.client.post(
            reverse("repositorio:upload_init"),
            data=json.dumps({"filename": "a.bin", "name": "a", "size": 1}),
            content_type="application/json",
        )
        self.assertEqual(r.status_code, 503)

    # --- metadados dinâmicos ---
    def test_file_update_saves_dynamic_metadata(self):
        self.client.force_login(self.member)
        obj = RepoFile.objects.create(name="x", object_key="repo/a/x", status="ready")
        self.client.post(reverse("repositorio:file_update", args=[obj.pk]), {
            "name": "Vaso 1",
            "metadata": json.dumps({"Período": "Neolítico", "Sítio": "Çatalhöyük"}),
        })
        obj.refresh_from_db()
        self.assertEqual(obj.name, "Vaso 1")
        self.assertEqual(obj.metadata["Sítio"], "Çatalhöyük")

    # --- download ---
    @mock.patch("repositorio.services.presign_get", return_value="https://b2/get")
    def test_download_redirects_to_signed_url(self, m_get):
        self.client.force_login(self.member)
        obj = RepoFile.objects.create(name="x", object_key="repo/a/x", status="ready")
        r = self.client.get(reverse("repositorio:file_download", args=[obj.pk]))
        self.assertEqual(r.status_code, 302)
        self.assertEqual(r.url, "https://b2/get")

    # --- render das telas (pega erro de template) ---
    def test_screens_render(self):
        self.client.force_login(self.member)
        obj = RepoFile.objects.create(name="x", object_key="repo/a/x", status="ready",
                                      metadata={"Período": "Neolítico"})
        MetadataTemplate.objects.create(name="Cerâmica", fields=["Período", "Sítio"])
        for url in [reverse("repositorio:index"),
                    reverse("repositorio:file_detail", args=[obj.pk]),
                    reverse("repositorio:templates"),
                    reverse("repositorio:template_create")]:
            with self.subTest(url=url):
                self.assertEqual(self.client.get(url).status_code, 200)

    # --- modelos de metadados ---
    def test_template_create(self):
        self.client.force_login(self.manager)
        self.client.post(reverse("repositorio:template_create"),
                         {"name": "Cerâmica", "fields": ["Período", "Sítio", "Período"]})
        t = MetadataTemplate.objects.get(name="Cerâmica")
        # duplicatas removidas pelo clean_fields_list
        self.assertEqual(t.fields, ["Período", "Sítio"])


@override_settings(
    B2_ENDPOINT="https://s3.example.com", B2_REGION="r",
    B2_KEY_ID="k", B2_APP_KEY="s", B2_BUCKET="b",
)
class PaginationTests(TestCase):
    """Paginação da lista de arquivos (seletor 5/10/15/20/25…)."""
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("pag", password="x")
        IntranetAccess.objects.create(user=cls.member, menu_repositorio=True)
        for i in range(12):
            RepoFile.objects.create(name=f"f{i}.pdf", object_key=f"k/f{i}.pdf", status="ready")

    def setUp(self):
        self.client.force_login(self.member)

    def test_default_page_size_is_10(self):
        r = self.client.get(reverse("repositorio:index"))
        self.assertEqual(len(r.context["page_obj"]), 10)
        self.assertEqual(r.context["per_page"], 10)
        self.assertEqual(r.context["page_obj"].paginator.num_pages, 2)

    def test_per_page_option_respected(self):
        r = self.client.get(reverse("repositorio:index"), {"per_page": 5})
        self.assertEqual(len(r.context["page_obj"]), 5)
        self.assertEqual(r.context["per_page"], 5)
        self.assertEqual(r.context["page_obj"].paginator.num_pages, 3)

    def test_invalid_per_page_falls_back_to_default(self):
        self.assertEqual(self.client.get(reverse("repositorio:index"), {"per_page": 7}).context["per_page"], 10)
        self.assertEqual(self.client.get(reverse("repositorio:index"), {"per_page": "x"}).context["per_page"], 10)

    def test_second_page_has_remainder(self):
        r = self.client.get(reverse("repositorio:index"), {"per_page": 5, "page": 3})
        self.assertEqual(len(r.context["page_obj"]), 2)  # 12 = 5 + 5 + 2
        self.assertEqual(r.context["page_obj"].number, 3)

    def test_out_of_range_page_clamps(self):
        r = self.client.get(reverse("repositorio:index"), {"per_page": 5, "page": 99})
        self.assertEqual(r.context["page_obj"].number, 3)  # última página

    def test_per_page_options_offered(self):
        opts = self.client.get(reverse("repositorio:index")).context["per_page_options"]
        self.assertEqual(opts[:5], [5, 10, 15, 20, 25])


@override_settings(
    B2_ENDPOINT="https://s3.example.com", B2_REGION="r",
    B2_KEY_ID="k", B2_APP_KEY="s", B2_BUCKET="b",
)
class PreviewTests(TestCase):
    """Endpoints de preview na intranet (mapa/3D/imagem/dados) + thumbnails na lista."""
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("prev", password="x")
        IntranetAccess.objects.create(user=cls.member, menu_repositorio=True)
        cls.outsider = User.objects.create_user("prev_out", password="x")
        IntranetAccess.objects.create(user=cls.outsider, menu_repositorio=False)

    def test_file_geo_404_for_non_map(self):
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.glb", object_key="k/a.glb", status="ready")
        self.assertEqual(self.client.get(reverse("repositorio:file_geo", args=[f.pk])).status_code, 404)

    def test_file_table_404_for_non_data(self):
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.kml", object_key="k/a.kml", status="ready")
        self.assertEqual(self.client.get(reverse("repositorio:file_table", args=[f.pk])).status_code, 404)

    def test_file_raw_404_for_map(self):
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.kml", object_key="k/a.kml", status="ready")
        self.assertEqual(self.client.get(reverse("repositorio:file_raw", args=[f.pk])).status_code, 404)

    def test_preview_requires_menu(self):
        self.client.force_login(self.outsider)
        f = RepoFile.objects.create(name="a.kml", object_key="k/a.kml", status="ready")
        self.assertEqual(self.client.get(reverse("repositorio:file_geo", args=[f.pk])).status_code, 403)

    @mock.patch("acervo.cache.converted", return_value={"type": "FeatureCollection", "features": []})
    def test_file_geo_returns_geojson_for_map(self, m_conv):
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.kmz", object_key="k/a.kmz", status="ready")
        r = self.client.get(reverse("repositorio:file_geo", args=[f.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["type"], "FeatureCollection")
        m_conv.assert_called_once()

    @mock.patch("repositorio.services.open_object")
    def test_file_raw_streams_image(self, m_open):
        class _Body:
            def iter_chunks(self):
                yield b"img-bytes"
        m_open.return_value = (_Body(), "image/png")
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.png", object_key="k/a.png", status="ready",
                                    content_type="image/png")
        r = self.client.get(reverse("repositorio:file_raw", args=[f.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(b"".join(r.streaming_content), b"img-bytes")

    def test_browse_shows_image_thumb_and_type_icon(self):
        self.client.force_login(self.member)
        img = RepoFile.objects.create(name="foto.jpg", object_key="k/foto.jpg", status="ready",
                                      content_type="image/jpeg")
        RepoFile.objects.create(name="mapa.kmz", object_key="k/mapa.kmz", status="ready")
        html = self.client.get(reverse("repositorio:index")).content.decode()
        self.assertIn(reverse("repositorio:file_raw", args=[img.pk]), html)  # thumbnail real da imagem
        self.assertIn("🗺️", html)  # ícone de tipo do KMZ

    def test_file_raw_404_for_non_previewable(self):
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.docx", object_key="k/a.docx", status="ready")
        self.assertEqual(self.client.get(reverse("repositorio:file_raw", args=[f.pk])).status_code, 404)

    @mock.patch("repositorio.services.open_object")
    def test_file_raw_streams_pdf(self, m_open):
        class _Body:
            def iter_chunks(self):
                yield b"%PDF-1.7 bytes"
        m_open.return_value = (_Body(), "application/pdf")
        self.client.force_login(self.member)
        f = RepoFile.objects.create(name="a.pdf", object_key="k/a.pdf", status="ready",
                                    content_type="application/pdf")
        r = self.client.get(reverse("repositorio:file_raw", args=[f.pk]))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r["Content-Type"], "application/pdf")
        self.assertEqual(b"".join(r.streaming_content), b"%PDF-1.7 bytes")
        # precisa poder ser embutido em iframe de mesma origem (não DENY)
        self.assertNotEqual(r.get("X-Frame-Options", ""), "DENY")

    def test_browse_pdf_is_previewable(self):
        self.client.force_login(self.member)
        pdf = RepoFile.objects.create(name="artigo.pdf", object_key="k/artigo.pdf", status="ready",
                                      content_type="application/pdf")
        html = self.client.get(reverse("repositorio:index")).content.decode()
        # a miniatura do PDF deve apontar para o endpoint de bytes (abre no popup)
        self.assertIn('data-raw-url="' + reverse("repositorio:file_raw", args=[pdf.pk]), html)
        self.assertIn('data-kind="pdf"', html)


class RepoFileAcervoTests(TestCase):
    """Campos/métodos de publicação do acervo público no RepoFile."""

    def test_kind_mapeia_extensoes(self):
        self.assertEqual(RepoFile(name="a.kml").kind(), "map")
        self.assertEqual(RepoFile(name="a.kmz").kind(), "map")
        self.assertEqual(RepoFile(name="a.glb").kind(), "3d")
        self.assertEqual(RepoFile(name="a.gltf").kind(), "3d")
        self.assertEqual(RepoFile(name="a.xlsx").kind(), "data")
        self.assertEqual(RepoFile(name="a.jpg").kind(), "image")
        self.assertEqual(RepoFile(name="a.pdf").kind(), "pdf")
        self.assertEqual(RepoFile(name="a.docx").kind(), "other")

    def test_display_title_cai_para_name(self):
        self.assertEqual(RepoFile(name="orig.kml").display_title(), "orig.kml")
        self.assertEqual(
            RepoFile(name="orig.kml", titulo_publico="Portos").display_title(),
            "Portos",
        )


@override_settings(
    B2_ENDPOINT="https://s3.example.com", B2_REGION="r",
    B2_KEY_ID="k", B2_APP_KEY="s", B2_BUCKET="b",
    STORAGES={
        "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
        "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
    },
)
class CuradoriaTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.member = User.objects.create_user("colab", password="x")
        IntranetAccess.objects.create(user=cls.member, menu_repositorio=True)

    def setUp(self):
        self.client.force_login(self.member)

    def _novo(self, name, key):
        return RepoFile.objects.create(name=name, object_key=key, status="ready")

    def _publicar(self, f, titulo="Portos"):
        return self.client.post(reverse("repositorio:file_update", args=[f.pk]), {
            "name": f.name, "acervo_form": "1", "publico": "on",
            "titulo_publico": titulo, "ordem": "0",
        })

    def test_publicar_gera_slug_e_data(self):
        f = self._novo("portos.kml", "k/p.kml")
        self._publicar(f)
        f.refresh_from_db()
        self.assertTrue(f.publico)
        self.assertEqual(f.public_slug, "portos")
        self.assertIsNotNone(f.publicado_em)

    def test_slug_colide_recebe_sufixo(self):
        a = self._novo("a.kml", "k/a.kml")
        b = self._novo("b.kml", "k/b.kml")
        self._publicar(a, "Portos")
        self._publicar(b, "Portos")
        a.refresh_from_db(); b.refresh_from_db()
        self.assertEqual({a.public_slug, b.public_slug}, {"portos", "portos-2"})

    def test_despublicar_mantem_slug(self):
        f = self._novo("c.kml", "k/c.kml")
        self._publicar(f)
        # despublica: marcador presente, checkbox ausente
        self.client.post(reverse("repositorio:file_update", args=[f.pk]), {
            "name": f.name, "acervo_form": "1", "titulo_publico": "Portos", "ordem": "0",
        })
        f.refresh_from_db()
        self.assertFalse(f.publico)
        self.assertEqual(f.public_slug, "portos")

    def test_acervo_list_so_publicos(self):
        pub = self._novo("pub.kml", "k/pub.kml")
        priv = self._novo("priv.kml", "k/priv.kml")
        self._publicar(pub)
        r = self.client.get(reverse("repositorio:acervo_list"))
        self.assertIn(pub, list(r.context["files"]))
        self.assertNotIn(priv, list(r.context["files"]))
