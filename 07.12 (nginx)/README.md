# Отчёт по домашнему заданию по практике с NGINX (07.12)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 13.12.2026
- **Задание:** 
  - Развернуть стенд с веб-приложениями (WordPress + Django + Node.js), объединить их через Nginx и обеспечить доступ с хостовой машины через проброс портов.

---

## Исходное состояние

- VMWare ESXI 
- Хостовая ОС: Ubuntu 24.04.1 LTS

---

## Ход работы
Структура проекта:
dynamicweb/
  - Vagrantfile
  - prov.yml
  - project:
    - docker-compose.yml
    - .env
    - nginx-conf:
      - nginx.conf
    - node:
      - test.js
    - python:
      - Dockerfile
      - requirements.txt
      - manage.py
      - mysite:
        - __init__.py
        - settings.py
        - urls.py
        - wsgi.py

### 1. Подготовка структуры и необходимых файлов
Создание директорий:
```
zenhert@linpro:~$ mkdir -p ~/dynamicweb/project/{nginx-conf,node,python/mysite}
zenhert@linpro:~$ cd ~/dynamicweb
```

Создание `Vagrantfile`:
```
zenhert@linpro:~/dynamicweb$ nano Vagrantfile
zenhert@linpro:~/dynamicweb$ cat Vagrantfile
Vagrant.configure(2) do |config|
  config.vm.provision "ansible" do |ansible|
    ansible.playbook = "prov.yml"
  end

  config.vm.define "DynamicWeb" do |vmconfig|
    vmconfig.vm.box = "ubuntu2404"   # Используем наш современный бокс
    vmconfig.vm.hostname = 'DynamicWeb'

    vmconfig.vm.network "forwarded_port", guest: 8083, host: 8083
    vmconfig.vm.network "forwarded_port", guest: 8081, host: 8081
    vmconfig.vm.network "forwarded_port", guest: 8082, host: 8082

    vmconfig.vm.provider "virtualbox" do |vbx|
      vbx.memory = "2048"
      vbx.cpus = "2"
      vbx.customize ["modifyvm", :id, '--audio', 'none']
    end
  end
end
```

Создание `prov.yml`:
```
zenhert@linpro:~/dynamicweb$ nano prov.yml
zenhert@linpro:~/dynamicweb$ cat prov.yml
---
- hosts: DynamicWeb
  become: yes
  gather_facts: true
  tasks:
    - name: Update apt cache
      apt:
        update_cache: yes
        cache_valid_time: 3600

    - name: Install Docker and Docker Compose
      apt:
        name:
          - docker.io
          - docker-compose-v2
        state: present

    - name: Add vagrant user to docker group
      user:
        name: vagrant
        groups: docker
        append: yes

    - name: Ensure Docker service is running
      systemd:
        name: docker
        state: started
        enabled: yes

    - name: Copy project directory to VM
      copy:
        src: project/
        dest: /home/vagrant/project/
        owner: vagrant
        group: vagrant
        mode: '0755'

    - name: Reset SSH connection to apply docker group
      meta: reset_connection

    - name: Run docker compose up
      shell:
        cmd: "docker compose up -d --build"
        chdir: /home/vagrant/project
      become_user: vagrant
```

Создание `project/.env`:
```
zenhert@linpro:~/dynamicweb$ nano project/.env
zenhert@linpro:~/dynamicweb$ cat project/.env
DB_NAME=wordpress
DB_ROOT_PASSWORD=dbpassword
MYSITE_SECRET_KEY=django-insecure-super-secret-key
DEBUG=True
```

Создание `project/docker-compose.yml`:
``` 
zenhert@linpro:~/dynamicweb$ nano project/docker-compose.yml
zenhert@linpro:~/dynamicweb$ cat project/docker-compose.yml
services:
  database:
    image: mysql:8.0
    container_name: database
    restart: unless-stopped
    environment:
      MYSQL_DATABASE: ${DB_NAME}
      MYSQL_ROOT_PASSWORD: ${DB_ROOT_PASSWORD}
    volumes:
      - ./dbdata:/var/lib/mysql
    command: '--default-authentication-plugin=mysql_native_password'
    networks:
      - app-network

  wordpress:
    image: wordpress:php8.2-fpm-alpine
    container_name: wordpress
    restart: unless-stopped
    environment:
      WORDPRESS_DB_HOST: database
      WORDPRESS_DB_NAME: "${DB_NAME}"
      WORDPRESS_DB_USER: root
      WORDPRESS_DB_PASSWORD: "${DB_ROOT_PASSWORD}"
    volumes:
      - ./wordpress:/var/www/html
    networks:
      - app-network
    depends_on:
      - database

  nginx:
    image: nginx:alpine
    container_name: nginx
    restart: unless-stopped
    ports:
      - 8083:8083
      - 8081:8081
      - 8082:8082
    volumes:
      - ./wordpress:/var/www/html
      - ./nginx-conf:/etc/nginx/conf.d
    networks:
      - app-network
    depends_on:
      - wordpress
      - app
      - node

  app:
    build: ./python
    container_name: app
    restart: always
    env_file:
      - .env
    command: "gunicorn --workers=2 --bind=0.0.0.0:8000 mysite.wsgi:application"
    networks:
      - app-network

  node:
    image: node:18-alpine
    container_name: node
    working_dir: /opt/server
    volumes:
      - ./node:/opt/server
    command: node test.js
    networks:
      - app-network

networks:
  app-network:
    driver: bridge
```

Создание `project/nginx-conf/nginx.conf`:
```
zenhert@linpro:~/dynamicweb$ nano project/nginx-conf/nginx.conf
zenhert@linpro:~/dynamicweb$ cat project/nginx-conf/nginx.conf
# WordPress (8083)
server {
    listen 8083;
    listen [::]:8083;
    server_name localhost;
    index index.php index.html index.htm;
    root /var/www/html;

    location ~ /.well-known/acme-challenge {
        allow all;
        root /var/www/html;
    }
    location / {
        try_files $uri $uri/ /index.php$is_args$args;
    }
    location ~ \.php$ {
        try_files $uri =404;
        fastcgi_split_path_info ^(.+\.php)(/.+)$;
        fastcgi_pass wordpress:9000;
        fastcgi_index index.php;
        include fastcgi_params;
        fastcgi_param SCRIPT_FILENAME $document_root$fastcgi_script_name;
        fastcgi_param PATH_INFO $fastcgi_path_info;
    }
    location = /favicon.ico { log_not_found off; access_log off; }
    location ~* \.(css|gif|ico|jpeg|jpg|js|png)$ {
        expires max;
        log_not_found off;
    }
}

# Django (8081)
upstream django {
  server app:8000;
}
server {
   listen 8081;
   listen [::]:8081;
   server_name localhost;
   location / {
     try_files $uri @proxy_to_app;
   }
   location @proxy_to_app {
     proxy_pass http://django;
     proxy_http_version 1.1;
     proxy_set_header Upgrade $http_upgrade;
     proxy_set_header Connection "upgrade";
     proxy_redirect off;
     proxy_set_header Host $host;
     proxy_set_header X-Real-IP $remote_addr;
     proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
     proxy_set_header X-Forwarded-Host $server_name;
   }
}

# Node.js (8082)
server {
   listen 8082;
   listen [::]:8082;
   server_name localhost;
   location / {
     proxy_pass http://node:3000;
     proxy_http_version 1.1;
     proxy_set_header Upgrade $http_upgrade;
     proxy_set_header Connection "upgrade";
     proxy_redirect off;
     proxy_set_header Host $host;
     proxy_set_header X-Real-IP $remote_addr;
     proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
     proxy_set_header X-Forwarded-Host $server_name;
   }
}
```

Создание `project/node/test.js`:
```
zenhert@linpro:~/dynamicweb$ nano project/node/test.js
zenhert@linpro:~/dynamicweb$ cat project/node/test.js
const http = require('http');
const hostname = '0.0.0.0';
const port = 3000;

const server = http.createServer((req, res) => {
  res.statusCode = 200;
  res.setHeader('Content-Type', 'text/plain');
  res.end('Hello from Node.js server!\n');
});

server.listen(port, hostname, () => {
  console.log(`Server running at http://${hostname}:${port}/`);
});
```

Создание `project/python/Dockerfile`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/Dockerfile
zenhert@linpro:~/dynamicweb$ cat project/python/Dockerfile
FROM python:3.10-slim
ENV APP_ROOT /src
RUN mkdir ${APP_ROOT}
WORKDIR ${APP_ROOT}
COPY requirements.txt ${APP_ROOT}/requirements.txt
RUN pip install -r ${APP_ROOT}/requirements.txt
ADD . ${APP_ROOT}
```

Создание `project/python/requirements.txt`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/requirements.txt
zenhert@linpro:~/dynamicweb$ cat project/python/requirements.txt
Django==4.2
gunicorn==21.2.0
```

Создание `project/python/manage.py`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/manage.py
zenhert@linpro:~/dynamicweb$ cat project/python/manage.py
#!/usr/bin/env python
import os
import sys

def main():
    os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
    try:
        from django.core.management import execute_from_command_line
    except ImportError as exc:
        raise ImportError(
            "Couldn't import Django."
        ) from exc
    execute_from_command_line(sys.argv)

if __name__ == '__main__':
    main()
```

Создание `project/python/mysite/__init__.py`:
```
zenhert@linpro:~/dynamicweb$ touch project/python/mysite/__init__.py
```

Создание `project/python/mysite/settings.py`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/mysite/settings.py
zenhert@linpro:~/dynamicweb$ cat project/python/mysite/settings.py
import os
import ast
from pathlib import Path

BASE_DIR = Path(__file__).resolve(strict=True).parent.parent
SECRET_KEY = os.getenv('MYSITE_SECRET_KEY', 'default-secret')
DEBUG = ast.literal_eval(os.getenv('DEBUG', 'True'))
ALLOWED_HOSTS = ['*']

INSTALLED_APPS = [
    'django.contrib.admin',
    'django.contrib.auth',
    'django.contrib.contenttypes',
    'django.contrib.sessions',
    'django.contrib.messages',
    'django.contrib.staticfiles',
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

ROOT_URLCONF = 'mysite.urls'

TEMPLATES = [
    {
        'BACKEND': 'django.template.backends.django.DjangoTemplates',
        'DIRS': [],
        'APP_DIRS': True,
        'OPTIONS': {
            'context_processors': [
                'django.template.context_processors.debug',
                'django.template.context_processors.request',
                'django.contrib.auth.context_processors.auth',
                'django.contrib.messages.context_processors.messages',
            ],
        },
    },
]

WSGI_APPLICATION = 'mysite.wsgi.application'

DATABASES = {
    'default': {
        'ENGINE': 'django.db.backends.sqlite3',
        'NAME': BASE_DIR / 'db.sqlite3',
    }
}

LANGUAGE_CODE = 'en-us'
TIME_ZONE = 'UTC'
USE_I18N = True
USE_TZ = True
STATIC_URL = '/static/'
DEFAULT_AUTO_FIELD = 'django.db.models.BigAutoField'
```

Создание `project/python/mysite/urls.py`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/mysite/urls.py
zenhert@linpro:~/dynamicweb$ cat project/python/mysite/urls.py
from django.contrib import admin
from django.urls import path
from django.http import HttpResponse

def hello_django(request):
    return HttpResponse("Hello from Django server!")

urlpatterns = [
    path('', hello_django),
    path('admin/', admin.site.urls),
]
```

Создание `project/python/mysite/wsgi.py`:
```
zenhert@linpro:~/dynamicweb$ nano project/python/mysite/wsgi.py
zenhert@linpro:~/dynamicweb$ cat project/python/mysite/wsgi.py
import os
from django.core.wsgi import get_wsgi_application

os.environ.setdefault('DJANGO_SETTINGS_MODULE', 'mysite.settings')
application = get_wsgi_application()
```

### 2. Запуск стенда и проверка
Запуск стенда:
```
zenhert@linpro:~/dynamicweb$ vagrant up
Bringing machine 'DynamicWeb' up with 'virtualbox' provider...

PLAY RECAP *********************************************************************
DynamicWeb                 : ok=7    changed=4    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
```

Проверка веб-сервера:
```
zenhert@linpro:~/dynamicweb$ curl -s http://localhost:8081
Hello from Django server!zenhert@linpro:~/dynamicweb$
zenhert@linpro:~/dynamicweb$ curl -s http://localhost:8082
Hello from Node.js server!
zenhert@linpro:~/dynamicweb$ curl -I http://localhost:8083
HTTP/1.1 302 Found
Server: nginx/1.31.11
Date: Sun, 13 Dec 2026 10:56:43 GMT
Content-Type: text/html; charset=UTF-8
Connection: keep-alive
X-Powered-By: PHP/8.2.36
Expires: Wed, 11 Jan 1984 05:00:00 GMT
Cache-Control: no-cache, must-revalidate, max-age=0, no-store, private
X-Redirect-By: WordPress
Location: http://localhost:8083/wp-admin/install.php
```
ЗЫ: `302 Found` с редиректом на `/wp-admin/install.php` - это ожидаемое поведение для чистого `WordPress`. `Nginx` успешно проксирует запросы в `PHP-FPM`, база данных доступна. При открытии в браузере откроется мастер установки `WordPress`, т.к. база данных пустая.
