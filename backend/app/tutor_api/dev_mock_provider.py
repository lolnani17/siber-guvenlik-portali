"""Explicitly enabled local-only mock; never a production fallback."""

from app.tutor_api.ports import TutorGenerationRequest, TutorGenerationResult


class DevelopmentMockTutorProvider:
    async def generate(self, request: TutorGenerationRequest) -> TutorGenerationResult:
        return TutorGenerationResult(
            answer="[GELİŞTİRME MOCK YANITI — gerçek AI çıktısı değildir] "
            "Tutor sağlayıcısı yerel geliştirme modunda taklit ediliyor.",
            source_found=False,
            citations=(),
            is_mock=True,
        )
