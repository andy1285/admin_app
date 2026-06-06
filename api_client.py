import requests
from typing import Optional, Dict, List, Any
from datetime import datetime
import logging

logger = logging.getLogger(__name__)


class APIClient:
    """Клиент для взаимодействия с FastAPI сервером"""

    def __init__(self, base_url: str, timeout: int = 30):
        self.base_url = base_url.rstrip('/')
        self.timeout = timeout
        self.token: Optional[str] = None
        self.session = requests.Session()

    def set_token(self, token: str):
        """Установить JWT токен"""
        self.token = token
        self.session.headers.update({'Authorization': f'Bearer {token}'})

    def clear_token(self):
        """Очистить токен"""
        self.token = None
        self.session.headers.pop('Authorization', None)

    def _request(self, method: str, endpoint: str, **kwargs) -> Dict:
        """Базовый запрос к API"""
        url = f"{self.base_url}{endpoint}"

        if 'timeout' not in kwargs:
            kwargs['timeout'] = self.timeout

        try:
            response = self.session.request(method, url, **kwargs)
            response.raise_for_status()
            return {
                'success': True,
                'data': response.json() if response.content else {},
                'status_code': response.status_code
            }
        except requests.exceptions.HTTPError as e:
            logger.error(f"HTTP Error: {e}")
            try:
                error_detail = e.response.json()
            except:
                error_detail = {'detail': str(e)}
            return {
                'success': False,
                'error': error_detail,
                'status_code': e.response.status_code
            }
        except requests.exceptions.RequestException as e:
            logger.error(f"Request Error: {e}")
            return {
                'success': False,
                'error': {'detail': f'Ошибка соединения с сервером: {str(e)}'},
                'status_code': 0
            }

    # ========== АВТОРИЗАЦИЯ ==========

    def login(self, login: str, password: str) -> Dict:
        """Вход в систему"""
        result = self._request('POST', '/api/auth/login',
                               json={'login': login, 'password': password})
        if result['success']:
            self.set_token(result['data']['access_token'])
        return result

    def logout(self):
        """Выход (очистка токена)"""
        self.clear_token()

    def get_current_user(self) -> Dict:
        """Получить текущего пользователя"""
        return self._request('GET', '/api/auth/me')

    # ========== ПОЛЬЗОВАТЕЛИ (ADMIN) ==========

    def get_all_users(self) -> Dict:
        """Получить всех пользователей"""
        return self._request('GET', '/api/admin/users')

    def create_user(self, user_data: Dict) -> Dict:
        """Создать пользователя"""
        return self._request('POST', '/api/admin/users', json=user_data)

    def deactivate_user(self, user_id: int) -> Dict:
        """Деактивировать пользователя"""
        return self._request('DELETE', f'/api/admin/users/{user_id}')

    def change_user_role(self, user_id: int, role: str) -> Dict:
        """Изменить роль пользователя"""
        return self._request('PUT', f'/api/admin/users/{user_id}/role',
                             json={'role': role})

    def get_admin_stats(self) -> Dict:
        """Получить статистику админа"""
        return self._request('GET', '/api/admin/stats')

    # ========== ДАТЧИКИ ==========

    def get_all_sensors(self) -> Dict:
        """Получить все датчики"""
        return self._request('GET', '/api/sensors')

    def get_sensor(self, sensor_id: str) -> Dict:
        """Получить датчик по ID"""
        return self._request('GET', f'/api/sensors/{sensor_id}')

    def get_sensors_count(self) -> Dict:
        """Количество датчиков"""
        return self._request('GET', '/api/sensors/count')

    def get_sensor_stats(self, sensor_id: str) -> Dict:
        """Статистика датчика"""
        return self._request('GET', f'/api/sensors/{sensor_id}/stats')

    # ========== ИЗМЕРЕНИЯ ==========

    def get_measurements(self, sensor_id: str, limit: int = 50,
                         hours: Optional[int] = None) -> Dict:
        """Измерения датчика"""
        params = {'limit': limit}
        if hours:
            params['hours'] = hours
        return self._request('GET', f'/api/sensors/{sensor_id}/measurements',
                             params=params)

    def get_latest_measurements(self) -> Dict:
        """Последние измерения всех датчиков"""
        return self._request('GET', '/api/measurements/latest-all')

    def get_measurement_stats(self, hours: int = 24) -> Dict:
        """Статистика измерений"""
        return self._request('GET', '/api/measurements/stats',
                             params={'hours': hours})

    # ========== НАРУШЕНИЯ ==========

    def get_recent_anomalies(self, limit: int = 10) -> Dict:
        """Последние нарушения"""
        return self._request('GET', '/api/anomalies/recent',
                             params={'limit': limit})

    def get_anomalies_today(self) -> Dict:
        """Нарушения за сегодня"""
        return self._request('GET', '/api/anomalies/today')

    def get_anomaly_stats(self) -> Dict:
        """Статистика нарушений"""
        return self._request('GET', '/api/anomalies/stats')

    # ========== MINISEED ==========

    def get_mseed_stations(self) -> Dict:
        """Станции miniSEED"""
        return self._request('GET', '/api/mseed/stations')

    def get_mseed_status(self) -> Dict:
        """Статус miniSEED мониторинга"""
        return self._request('GET', '/api/mseed/status')

    # ========== ВИБРАЦИЯ (БАЙКАЛ) ==========

    def get_vibration_latest(self) -> Dict:
        """Последняя вибрация"""
        return self._request('GET', '/api/baikal/vibration/latest')

    def get_vibration_history(self, limit: int = 10) -> Dict:
        """История вибраций"""
        return self._request('GET', '/api/baikal/vibration/history',
                             params={'limit': limit})

    def get_vibration_stats(self, hours: int = 24) -> Dict:
        """Статистика вибраций"""
        return self._request('GET', '/api/baikal/vibration/stats',
                             params={'hours': hours})

    # ========== НОВОСТИ ==========

    def get_geoecology_news(self, limit: int = 30) -> Dict:
        """Новости геоэкологии"""
        return self._request('GET', '/api/news/geoecology',
                             params={'limit': limit})

    # ========== HEALTH CHECK ==========

    def health_check(self) -> Dict:
        """Проверка здоровья сервера"""
        return self._request('GET', '/api/health')


api_client = APIClient('http://localhost:8000')
