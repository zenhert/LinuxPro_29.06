# Отчёт по домашнему заданию по практике с LDAP (23.11)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 03.12.2026
- **Задание:** 
  - Установить FreeIPA;
  - Написать Ansible-playbook для конфигурации клиента;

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
    - server.yml
    - clients.yml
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
zenhert@linpro:~/freeipa-lab$ nano Vagrantfile
zenhert@linpro:~/freeipa-lab$ cat Vagrantfile
Vagrant.configure("2") do |config|
  config.vm.box = "almalinux/9"

  config.vm.provider :virtualbox do |v|
    v.memory = 4096
    v.cpus = 2
  end

  boxes = [
    { :name => "ipa.otus.lan",     :ip => "192.168.57.10" },
    { :name => "client1.otus.lan", :ip => "192.168.57.11" },
    { :name => "client2.otus.lan", :ip => "192.168.57.12" }
  ]

  boxes.each do |opts|
    config.vm.define opts[:name] do |box|
      box.vm.hostname = opts[:name]
      box.vm.network "private_network", ip: opts[:ip]
    end
  end
end
```

Создание `ansible.cfg`:
```
zenhert@linpro:~/freeipa-lab$ nano ansible.cfg
zenhert@linpro:~/freeipa-lab$ cat ansible.cfg
[defaults]
host_key_checking = false
inventory = ansible/hosts
command_warnings = false
```

Создание `ansible/hosts`:
```
zenhert@linpro:~/freeipa-lab$ nano ansible/hosts
zenhert@linpro:~/freeipa-lab$ cat ansible/hosts
[ipaserver]
ipa.otus.lan ansible_host=192.168.57.10 ansible_user=vagrant ansible_ssh_private_key_file=./.vagrant/machines/ipa.otus.lan/virtualbox/private_key

[ipaclients]
client1.otus.lan ansible_host=192.168.57.11 ansible_user=vagrant ansible_ssh_private_key_file=./.vagrant/machines/client1.otus.lan/virtualbox/private_key
client2.otus.lan ansible_host=192.168.57.12 ansible_user=vagrant ansible_ssh_private_key_file=./.vagrant/machines/client2.otus.lan/virtualbox/private_key
zenhert@linpro:~/freeipa-lab$
```

Создание `ansible/server.yml`:
``` 
zenhert@linpro:~/freeipa-lab$ nano ansible/server.yml
zenhert@linpro:~/freeipa-lab$ cat ansible/server.yml
---
- name: Install and configure FreeIPA Server
  hosts: ipaserver
  become: yes
  vars:
    ipa_domain: "otus.lan"
    ipa_realm: "OTUS.LAN"
    ipa_ds_password: "DirManagerPass123"
    ipa_admin_password: "otus2022"
    ipa_forwarder: "10.0.2.3"

  tasks:
    - name: Disable SELinux
      ansible.posix.selinux:
        state: disabled
      notify: reboot required

    - name: Set timezone
      community.general.timezone:
        name: Europe/Moscow

    - name: Deploy /etc/hosts with IPA server entry
      template:
        src: templates/hosts.j2
        dest: /etc/hosts
        owner: root
        group: root
        mode: '0644'

    - name: Install FreeIPA server packages
      dnf:
        name:
          - freeipa-server
          - ipa-server-dns
        state: present
        update_cache: true

    - name: Install firewalld and python3-firewall
      dnf:
        name:
          - firewalld
          - python3-firewall
        state: present

    - name: Ensure firewalld is running and enabled
      systemd:
        name: firewalld
        state: started
        enabled: yes

    - name: Wait for firewalld to be ready
      pause:
        seconds: 3

    - name: Open firewall ports for FreeIPA
      ansible.posix.firewalld:
        service: "{{ item }}"
        permanent: yes
        state: enabled
        immediate: yes
      loop:
        - freeipa-4
        - dns

    - name: Run ipa-server-install (unattended)
      command: >
        ipa-server-install -U
        --hostname=ipa.otus.lan
        --realm={{ ipa_realm }}
        --domain={{ ipa_domain }}
        --ds-password={{ ipa_ds_password }}
        --admin-password={{ ipa_admin_password }}
        --setup-dns
        --forwarder={{ ipa_forwarder }}
        --mkhomedir
      args:
        creates: /etc/ipa/default.conf

    - name: Force-reset admin password to ensure consistency
      ansible.builtin.command:
        cmd: kadmin.local -q "cpw admin -pw {{ ipa_admin_password }}"
      register: kadmin_result
      changed_when: false
      failed_when: kadmin_result.rc != 0
      no_log: true

    - name: Create user otus-user
      freeipa.ansible_freeipa.ipauser:
        name: otus-user
        first: Otus
        last: User
        password: "OtusPass123"
        ipaadmin_password: "{{ ipa_admin_password }}"
        ipaadmin_principal: admin
        state: present

  handlers:
    - name: reboot required
      ansible.builtin.reboot:
        reboot_timeout: 300
```

Создание `ansible/clients.yml`:
```
zenhert@linpro:~/freeipa-lab$ nano ansible/clients.yml
zenhert@linpro:~/freeipa-lab$ cat ansible/clients.yml
---
- name: Configure IPA Clients
  hosts: ipaclients
  become: yes
  collections:
    - freeipa.ansible_freeipa
  vars:
    ipaadmin_principal: admin
    ipaadmin_password: "otus2022"
    ipaclient_domain: "otus.lan"
    ipaclient_realm: "OTUS.LAN"
    ipaclient_servers: ["ipa.otus.lan"]
    ipaclient_dns_servers: ["192.168.57.10"]
    ipaclient_mkhomedir: true
    ipaclient_no_ntp: true
    ipaclient_use_otp: false

  tasks:
    - name: Ensure ansible-freeipa is installed
      dnf:
        name: ansible-freeipa
        state: present

    - name: Disable SELinux
      ansible.posix.selinux:
        state: disabled

    - name: Set timezone
      community.general.timezone:
        name: Europe/Moscow

    - name: Deploy /etc/hosts
      template:
        src: templates/hosts.j2
        dest: /etc/hosts
        owner: root
        group: root
        mode: '0644'

    - name: Enroll client to IPA domain
      include_role:
        name: freeipa.ansible_freeipa.ipaclient
```

Создание шаблонов:
```
zenhert@linpro:~/freeipa-lab$ nano ansible/templates/hosts.j2
zenhert@linpro:~/freeipa-lab$ cat ansible/templates/hosts.j2
127.0.0.1   localhost localhost.localdomain localhost4 localhost4.localdomain4
::1         localhost localhost.localdomain localhost6 localhost6.localdomain6
192.168.57.10 ipa.otus.lan ipa
```

### 2. Запуск стенда и проверка
Запуск стенда:
```
zenhert@linpro:~/freeipa-lab$ vagrant up
Bringing machine 'ipa.otus.lan' up with 'virtualbox' provider...
Bringing machine 'client1.otus.lan' up with 'virtualbox' provider...
Bringing machine 'client2.otus.lan' up with 'virtualbox' provider...
zenhert@linpro:~/freeipa-lab$ vagrant status
Current machine states:

ipa.otus.lan              running (virtualbox)
client1.otus.lan          running (virtualbox)
client2.otus.lan          running (virtualbox)
```

Настройка сервера:
```
zenhert@linpro:~/freeipa-lab$ ansible-playbook ansible/server.yml
PLAY RECAP **************************************************************************************************************************************************************************************************************************************************************************
ipa.otus.lan               : ok=10   changed=9    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
```

Проверка сервера:
```
zenhert@linpro:~/freeipa-lab$ vagrant ssh ipa.otus.lan -c "sudo ipa-getkeytab -p admin -k /root/admin.keytab -D 'cn=Directory Manager' -w DirManagerPass123"
Keytab successfully retrieved and stored in: /root/admin.keytab
zenhert@linpro:~/freeipa-lab$ vagrant ssh ipa.otus.lan -c "sudo kinit -kt /root/admin.keytab admin && sudo klist"
Ticket cache: KCM:0
Default principal: admin@OTUS.LAN

Valid starting       Expires              Service principal
12/04/2026 20:15:20  12/05/2026 19:33:42  krbtgt/OTUS.LAN@OTUS.LAN
```

Подключение клиентов:
```
zenhert@linpro:~/freeipa-lab$ ansible-playbook ansible/clients.yml
PLAY RECAP ******************************************************************************************************************************************************************************************
client1.otus.lan           : ok=29   changed=17   unreachable=0    failed=0    skipped=28   rescued=0    ignored=0
client2.otus.lan           : ok=29   changed=17   unreachable=0    failed=0    skipped=28   rescued=0    ignored=0
```

Проверка клиента:
```
zenhert@linpro:~/freeipa-lab$ vagrant ssh client1.otus.lan
Last login: Tue Dec  8 22:00:54 2026 from 192.168.57.1
[vagrant@client1 ~]$ kinit otus-user
Password for otus-user@OTUS.LAN:
[vagrant@client1 ~]$ klist
Ticket cache: KCM:1000
Default principal: otus-user@OTUS.LAN

Valid starting       Expires              Service principal
12/08/2026 22:02:02  12/09/2026 22:01:21  krbtgt/OTUS.LAN@OTUS.LAN
```

На `client1` успешно получен билет для пользователя otus-user, созданного на сервере FreeIPA. Это подтверждает, что LDAP-аутентификация и интеграция Kerberos работают корректно: пользователь, заведенный централизованно на сервере, может аутентифицироваться на клиенте.