# Отчёт по домашнему заданию по практике с LDAP (23.11)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 29.11.2026
- **Задание:** 
  - Установить FreeIPA;
  - Написать Ansible-playbook для конфигурации клиента;
  - *Настроить аутентификацию по SSH-ключам;
  - **Firewall должен быть включен на сервере и на клиенте.

---

## Исходное состояние

- VMWare ESXI 
- Хостовая ОС: Ubuntu 24.04.1 LTS

---

## Ход работы
Структура проекта:
freeipa-lab:
  - Vagrantfile
  - ansible.cfg
  - ansible:
    - hosts
    - provision.yml
    - templates:
      - hosts.j2
  - README.md

### 1. Подготовка структуры и необходимых файлов
Создание директорий:
```
zenhert@linpro:~$ mkdir -p ~/freeipa-lab/ansible/templates
zenhert@linpro:~$ cd ~/freeipa-lab
```

Создание `Vagrantfile`:
```

```

Создание `ansible.cfg`:
```

```

Создание `ansible/hosts`:
```

```

Создание `ansible/provision.yml`:
``` 

```

Создание шаблонов:
```

```
```

```

### 2. Запуск стенда и проверка
Запуск стенда:
```
zenhert@linpro:~/vlan-lacp-lab$ vagrant up
Bringing machine 'inetRouter' up with 'virtualbox' provider...
Bringing machine 'centralRouter' up with 'virtualbox' provider...
Bringing machine 'office1Router' up with 'virtualbox' provider...
Bringing machine 'testClient1' up with 'virtualbox' provider...
Bringing machine 'testServer1' up with 'virtualbox' provider...
Bringing machine 'testClient2' up with 'virtualbox' provider...
Bringing machine 'testServer2' up with 'virtualbox' provider...
PLAY RECAP *********************************************************************
centralRouter              : ok=8    changed=3    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
inetRouter                 : ok=8    changed=3    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
testClient1                : ok=5    changed=1    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
testClient2                : ok=5    changed=1    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
testServer1                : ok=5    changed=1    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
testServer2                : ok=5    changed=1    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
zenhert@linpro:~/vlan-lacp-lab$ vagrant status
Current machine states:
inetRouter                running (virtualbox)
centralRouter             running (virtualbox)
office1Router             running (virtualbox)
testClient1               running (virtualbox)
testServer1               running (virtualbox)
testClient2               running (virtualbox)
testServer2               running (virtualbox)
```

Проверка изоляции и связности VLAN:
```


Проверка `Bonding`:
```


Проверка отказоустойчивости `Bonding`:
```
