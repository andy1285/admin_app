from flask import Flask, render_template, request, redirect, url_for, flash, session, jsonify
from functools import wraps
from config import Config
from api_client import api_client
from datetime import datetime, timedelta
import os
import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

app = Flask(__name__)
app.config.from_object(Config)


# ========== DECORATORS ==========

def login_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if 'user' not in session:
            flash('Пожалуйста, войдите в систему', 'warning')
            return redirect(url_for('login'))
        return f(*args, **kwargs)

    return decorated_function


def admin_required(f):
    @wraps(f)
    @login_required
    def decorated_function(*args, **kwargs):
        if session.get('user', {}).get('role') != 'admin':
            flash('Требуется роль администратора', 'error')
            return redirect(url_for('dashboard'))
        return f(*args, **kwargs)

    return decorated_function


@app.before_request
def check_api_token():
    """Восстановление токена и проверка пользователя"""
    if 'user' in session and 'token' in session:
        if not api_client.token:
            api_client.set_token(session['token'])
    elif 'token' in session and 'user' not in session:
        try:
            api_client.set_token(session['token'])
            result = api_client.get_current_user()
            if result.get('success'):
                session['user'] = result['data']
            else:
                session.clear()
        except Exception:
            pass


# ========== ROUTES ==========

@app.route('/')
@login_required
def dashboard():
    try:
        sensors_result = api_client.get_sensors_count()
        measurements_result = api_client.get_measurement_stats(hours=24)
        anomalies_result = api_client.get_anomalies_today()
        vibration_result = api_client.get_vibration_latest()
        latest_measurements = api_client.get_latest_measurements()
        news_result = api_client.get_geoecology_news(limit=5)

        latest_data = latest_measurements.get('data') if latest_measurements.get('success') else []
        news_data = news_result.get('data') if news_result.get('success') else []

        return render_template('dashboard.html',
                               sensors_count=sensors_result.get('data', {'total': 0, 'active': 0}),
                               measurements=measurements_result.get('data',
                                                                    {'total_measurements': 0, 'average_noise': 0}),
                               anomalies=anomalies_result.get('data', {'anomalies_today': 0, 'total_danger': 0}),
                               vibration=vibration_result.get('data', {'vibration_level': 0, 'is_anomaly': False}),
                               latest_measurements=(latest_data if isinstance(latest_data, list) else [])[:10],
                               news=(news_data if isinstance(news_data, list) else [])[:5],
                               user=session.get('user', {}))
    except Exception as e:
        logger.error(f"Error in dashboard: {e}")
        return render_template('dashboard.html',
                               sensors_count={'total': 0, 'active': 0},
                               measurements={'total_measurements': 0, 'average_noise': 0},
                               anomalies={'anomalies_today': 0, 'total_danger': 0},
                               vibration={'vibration_level': 0, 'is_anomaly': False},
                               latest_measurements=[],
                               news=[],
                               user=session.get('user', {}),
                               error=str(e))


@app.route('/login', methods=['GET', 'POST'])
def login():
    if 'user' in session:
        return redirect(url_for('dashboard'))

    if request.method == 'POST':
        login = request.form.get('login')
        password = request.form.get('password')

        result = api_client.login(login, password)

        if result['success']:
            user_data = result['data']['user']
            session['user'] = {
                'id': user_data.get('id'),
                'login': user_data.get('login'),
                'role': user_data.get('role'),
                'full_name': user_data.get('full_name', ''),
                'is_active': user_data.get('is_active', True)
            }
            session['token'] = result['data']['access_token']
            session.permanent = True
            api_client.set_token(result['data']['access_token'])

            logger.info(f"LOGIN SUCCESS: user={session['user']}")
            logger.info(f"LOGIN SUCCESS: role={session['user'].get('role')}")

            flash(f'Добро пожаловать, {user_data.get("full_name", login)}!', 'success')
            return redirect(url_for('dashboard'))
        else:
            error_msg = result.get('error', {}).get('detail', 'Ошибка входа')
            flash(error_msg, 'error')

    return render_template('login.html')


@app.route('/logout')
@login_required
def logout():
    api_client.logout()
    session.clear()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('login'))


@app.route('/sensors')
@login_required
def sensors():
    try:
        result = api_client.get_all_sensors()
        if result['success']:
            return render_template('sensors.html', sensors=result['data'], user=session.get('user'))
        else:
            flash('Ошибка загрузки датчиков', 'error')
            return render_template('sensors.html', sensors=[])
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('sensors.html', sensors=[])


@app.route('/sensor/<sensor_id>')
@login_required
def sensor_detail(sensor_id):
    try:
        sensor_result = api_client.get_sensor(sensor_id)
        measurements_result = api_client.get_measurements(sensor_id, limit=100)

        sensor_data = sensor_result.get('data', {}) if sensor_result.get('success') else {}
        measurements_data = measurements_result.get('data', []) if measurements_result.get('success') else []

        return render_template('sensor_detail.html',
                               sensor=sensor_data,
                               measurements=measurements_data if isinstance(measurements_data, list) else [],
                               user=session.get('user'))
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return redirect(url_for('sensors'))


# ========== ПРОКСИ-МАРШРУТЫ ДЛЯ CRUD ОПЕРАЦИЙ ==========

@app.route('/api/sensors/create', methods=['POST'])
@login_required
def proxy_create_sensor():
    """Прокси для создания датчика через FastAPI"""
    if session.get('user', {}).get('role') != 'admin':
        flash('Требуется роль администратора', 'error')
        return redirect(url_for('sensors'))

    sensor_data = {
        'sensor_id': request.form.get('sensor_id'),
        'name': request.form.get('name'),
        'address': request.form.get('address'),
        'sensor_type': request.form.get('sensor_type'),
        'latitude': request.form.get('latitude', type=float),
        'longitude': request.form.get('longitude', type=float),
    }

    result = api_client._request('POST', '/api/sensors/create', json=sensor_data)

    if result['success']:
        flash('Датчик создан', 'success')
    else:
        error = result.get('error', {}).get('detail', 'Ошибка')
        flash(f'Ошибка: {error}', 'error')

    return redirect(url_for('sensors'))


@app.route('/api/sensors/edit/<sensor_id>', methods=['POST'])
@login_required
def proxy_edit_sensor(sensor_id):
    """Прокси для редактирования датчика"""
    if session.get('user', {}).get('role') != 'admin':
        flash('Требуется роль администратора', 'error')
        return redirect(url_for('sensors'))

    sensor_data = {
        'name': request.form.get('name'),
        'address': request.form.get('address'),
        'status': request.form.get('status'),
        'sensor_type': request.form.get('sensor_type'),
    }

    result = api_client._request('PUT', f'/api/sensors/{sensor_id}', json=sensor_data)

    if result['success']:
        flash('Датчик обновлён', 'success')
    else:
        error = result.get('error', {}).get('detail', 'Ошибка')
        flash(f'Ошибка: {error}', 'error')

    return redirect(url_for('sensors'))


@app.route('/api/sensors/delete/<sensor_id>')
@login_required
def proxy_delete_sensor(sensor_id):
    """Прокси для удаления датчика"""
    if session.get('user', {}).get('role') != 'admin':
        flash('Требуется роль администратора', 'error')
        return redirect(url_for('sensors'))

    result = api_client._request('DELETE', f'/api/sensors/{sensor_id}')

    if result['success']:
        flash('Датчик удалён', 'success')
    else:
        error = result.get('error', {}).get('detail', 'Ошибка')
        flash(f'Ошибка: {error}', 'error')

    return redirect(url_for('sensors'))


@app.route('/api/admin/users/create', methods=['POST'])
@admin_required
def proxy_create_user():
    """Прокси для создания пользователя"""
    user_data = {
        'login': request.form.get('login'),
        'password': request.form.get('password'),
        'full_name': request.form.get('full_name', ''),
        'role': request.form.get('role', 'user')
    }

    result = api_client.create_user(user_data)

    if result['success']:
        flash('Пользователь создан', 'success')
    else:
        error = result.get('error', {}).get('detail', 'Ошибка создания')
        flash(error, 'error')

    return redirect(url_for('users'))


@app.route('/api/admin/users/<int:user_id>/toggle_role')
@admin_required
def proxy_toggle_user_role(user_id):
    """Прокси для изменения роли пользователя"""
    current_role = request.args.get('current_role', 'user')
    new_role = 'admin' if current_role != 'admin' else 'user'

    result = api_client.change_user_role(user_id, new_role)

    if result['success']:
        flash(f'Роль изменена на {new_role}', 'success')
    else:
        flash('Ошибка изменения роли', 'error')

    return redirect(url_for('users'))


@app.route('/api/admin/users/<int:user_id>/deactivate')
@admin_required
def proxy_deactivate_user(user_id):
    """Прокси для деактивации пользователя"""
    result = api_client.deactivate_user(user_id)

    if result['success']:
        flash('Пользователь деактивирован', 'success')
    else:
        flash('Ошибка деактивации', 'error')

    return redirect(url_for('users'))


# ========== ОСТАЛЬНЫЕ МАРШРУТЫ ==========

@app.route('/users')
@admin_required
def users():
    try:
        result = api_client.get_all_users()
        if result['success']:
            return render_template('users.html', users=result['data'], current_user=session.get('user'))
        else:
            flash('Ошибка загрузки пользователей', 'error')
            return render_template('users.html', users=[])
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('users.html', users=[])


@app.route('/anomalies')
@login_required
def anomalies():
    try:
        recent = api_client.get_recent_anomalies(limit=50)
        anomalies_data = recent.get('data', {})
        return render_template('anomalies.html',
                               anomalies=anomalies_data,
                               user=session.get('user'))
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('anomalies.html', anomalies={})


@app.route('/vibration')
@login_required
def vibration():
    try:
        latest = api_client.get_vibration_latest()
        history = api_client.get_vibration_history(limit=50)
        stats = api_client.get_vibration_stats(hours=24)

        return render_template('vibration.html',
                               latest=latest.get('data', {}) if latest.get('success') else {},
                               history=history.get('data', []) if history.get('success') else [],
                               stats=stats.get('data', {}) if stats.get('success') else {},
                               user=session.get('user'))
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('vibration.html',
                               latest={},
                               history=[],
                               stats={},
                               user=session.get('user'))


@app.route('/mseed')
@login_required
def mseed():
    """MiniSEED мониторинг"""
    try:
        stations = api_client.get_mseed_stations()
        status = api_client.get_mseed_status()
        return render_template('mseed.html',
                               stations=stations.get('data', {}).get('stations', []),
                               status=status.get('data', {}),
                               user=session.get('user'))
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('mseed.html')


@app.route('/mseed_monitoring')
@login_required
def mseed_monitoring():
    """Псевдоним для /mseed"""
    return redirect(url_for('mseed'))


@app.route('/news')
@login_required
def news():
    try:
        result = api_client.get_geoecology_news(limit=50)
        return render_template('news.html', news=result.get('data', []), user=session.get('user'))
    except Exception as e:
        flash(f'Ошибка: {str(e)}', 'error')
        return render_template('news.html')


@app.route('/api/status')
@login_required
def api_status():
    result = api_client.health_check()
    return jsonify(result)


# ========== ERROR HANDLERS ==========

@app.errorhandler(404)
def not_found(error):
    return render_template('error.html', error_code=404, error_message='Страница не найдена', user=session.get('user', {})), 404


@app.errorhandler(500)
def internal_error(error):
    return render_template('error.html', error_code=500, error_message='Внутренняя ошибка сервера', user=session.get('user', {})), 500


# ========== RUN ==========

if __name__ == '__main__':
    logger.info("Запуск Flask приложения...")
    logger.info(f"API Server: {app.config['API_SERVER_URL']}")
    os.makedirs(app.config.get('UPLOAD_FOLDER', 'uploads'), exist_ok=True)
    app.run(host='0.0.0.0', port=5000, debug=True)