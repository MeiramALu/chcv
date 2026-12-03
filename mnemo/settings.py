"""МнемоСурет — Django баптаулары. Құпия мәндер .env файлынан оқылады."""
from pathlib import Path
import os

from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BASE_DIR / '.env')


def env_bool(name, default=False):
    return os.getenv(name, str(default)).strip().lower() in ('1', 'true', 'yes', 'on')


SECRET_KEY = os.getenv('DJANGO_SECRET_KEY', 'dev-only-insecure-key-change-me')
DEBUG = env_bool('DJANGO_DEBUG', True)
ALLOWED_HOSTS = [h.strip() for h in os.getenv('DJANGO_ALLOWED_HOSTS', '127.0.0.1,localhost').split(',') if h.strip()]
CSRF_TRUSTED_ORIGINS = [o.strip() for o in os.getenv('DJANGO_CSRF_TRUSTED_ORIGINS', '').split(',') if o.strip()]

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
    'core',
]

MIDDLEWARE = [
    'django.middleware.security.SecurityMiddleware',
    'django.contrib.sessions.middleware.SessionMiddleware',
    'django.middleware.common.CommonMiddleware',
    'django.middleware.csrf.CsrfViewMiddleware',
    'django.contrib.auth.middleware.AuthenticationMiddleware',
    'django.contrib.messages.middleware.MessageMiddleware',
    'django.middleware.clickjacking.XFrameOptionsMiddleware',
]

ROOT_URLCONF = 'mnemo.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
                'core.context.student',
            ],
        },
    },
]

WSGI_APPLICATION = 'mnemo.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

AUTH_PASSWORD_VALIDATORS = [
    {'NAME': 'django.contrib.auth.password_validation.UserAttributeSimilarityValidator'},
    {'NAME': 'django.contrib.auth.password_validation.MinimumLengthValidator'},
    {'NAME': 'django.contrib.auth.password_validation.CommonPasswordValidator'},
    {'NAME': 'django.contrib.auth.password_validation.NumericPasswordValidator'},
]

LANGUAGE_CODE = 'kk'
TIME_ZONE = 'Asia/Almaty'
USE_I18N = True
USE_TZ = True

STATIC_URL = 'static/'
STATIC_ROOT = BASE_DIR / 'staticfiles'
MEDIA_URL = 'media/'
MEDIA_ROOT = BASE_DIR / 'media'

DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'

# --- ElevenLabs (қазақша дыбыстау) ---
ELEVENLABS_API_KEY = os.getenv('ELEVENLABS_API_KEY', '')
ELEVENLABS_VOICE_ID = os.getenv('ELEVENLABS_VOICE_ID', 'JBFqnCBsd6RMkjVDRZzb')  # George — қазақша ең анық (сынақ бойынша)
ELEVENLABS_MODEL = os.getenv('ELEVENLABS_MODEL', 'eleven_v3')  # қазақ тілін (kk) қолдайтын модель
ELEVENLABS_LANGUAGE = os.getenv('ELEVENLABS_LANGUAGE', 'kk')
ELEVENLABS_STABILITY = float(os.getenv('ELEVENLABS_STABILITY', '1.0'))  # v3: 0.0 / 0.5 / 1.0 — 1.0 айтылымы тұрақты

# Кілт жоқ болса — тегін қазақша дауыс (Microsoft Edge TTS, kk-KZ-AigulNeural / kk-KZ-DauletNeural)
EDGE_TTS_FALLBACK = env_bool('EDGE_TTS_FALLBACK', True)
EDGE_TTS_VOICE = os.getenv('EDGE_TTS_VOICE', 'kk-KZ-AigulNeural')

# --- Қауіпсіздік және құрылғылар ---
TEACHER_PIN = os.getenv('TEACHER_PIN', '').strip()              # бос болса — мұғалім беттері ашық
GENERATE_COOLDOWN = float(os.getenv('GENERATE_COOLDOWN', '3'))  # секунд: суретті жиі генерациялаудан қорғау
DEVICE_TOKEN = os.getenv('DEVICE_TOKEN', '').strip()            # ESP32/STM32 үшін /api/device/* кілті

# --- Сурет генераторы ---
IMAGE_PROVIDER = os.getenv('IMAGE_PROVIDER', 'pollinations')  # pollinations | none
POLLINATIONS_TOKEN = os.getenv('POLLINATIONS_TOKEN', '')
POLLINATIONS_MODEL = os.getenv('POLLINATIONS_MODEL', 'flux')
IMAGE_SIZE = int(os.getenv('IMAGE_SIZE', '768'))
IMAGE_TIMEOUT = int(os.getenv('IMAGE_TIMEOUT', '120'))
