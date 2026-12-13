from functools import lru_cache
from pathlib import Path

from app.core.errors import ServiceUnavailable
from app.services.interfaces import CampusPulseBackend
from app.services.dataset_repository import CampusDatasetRepository
from app.services.mock_adapters import MockCampusPulseServices
from app.core.config import get_settings
from app.services.ml_adapter import DatasetMLCampusPulseServices
from app.services.recommendation_llm import DeepSeekRecommendationAdvisor
from app.services.weather_service import OpenMeteoWeatherService


@lru_cache
def get_services() -> CampusPulseBackend:
    """Single composition point for offline mocks or dataset/weather/ML adapters."""
    settings = get_settings()
    if settings.use_mock_services:
        return MockCampusPulseServices()
    backend_dir = _backend_dir()
    dataset_path = backend_dir / "data" / "campus_dataset_merged.csv.gz"
    if dataset_path.is_file():
        repository = CampusDatasetRepository(dataset_path)
        weather = OpenMeteoWeatherService(
            latitude=settings.weather_latitude,
            longitude=settings.weather_longitude,
            location=settings.weather_location,
            cache_dir=backend_dir / "data" / "weather_cache",
            timeout_seconds=settings.weather_timeout_seconds,
            cache_ttl_seconds=settings.weather_cache_ttl_seconds,
        )
        advisor = DeepSeekRecommendationAdvisor(
            api_key=settings.deepseek_api_key,
            base_url=settings.deepseek_base_url,
            model=settings.deepseek_model,
            timeout_seconds=settings.deepseek_timeout_seconds,
        )
        service_class = DatasetMLCampusPulseServices
        if settings.ml_model_source == "person3":
            from app.services.person3_adapter import Person3CampusServices
            service_class = Person3CampusServices
        return service_class(
            repository,
            weather,
            backend_dir / "models",
            tariff_per_kwh=settings.electricity_tariff_inr_per_kwh,
            emission_factor_kg_per_kwh=settings.grid_emission_factor_kg_per_kwh,
            optimization_max_runtime_seconds=settings.optimization_max_runtime_seconds,
            recommendation_advisor=advisor,
        )
    raise ServiceUnavailable("Campus dataset")


def _backend_dir() -> Path:
    return Path(__file__).resolve().parents[2]
