# Отчёт по домашнему заданию по практике с LDAP (23.11)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 03.12.2026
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
    - server.yml
    - clients.yml
    - ssh_keys.yml
    - create_user.yml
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
    ipa_ds_password: "DirManagerPass123"   # Пароль Directory Manager (мин. 8 символов)
    ipa_admin_password: "otus2022"         # Пароль IPA admin (мин. 8 символов)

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
        --no-forwarders
        --mkhomedir
      args:
        creates: /etc/ipa/default.conf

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

    - name: Tell NetworkManager not to manage /etc/resolv.conf
      ansible.builtin.lineinfile:
        path: /etc/NetworkManager/NetworkManager.conf
        insertafter: '^\[main\]'
        line: 'dns=none'
      notify: restart NetworkManager

    - name: Write /etc/resolv.conf pointing to FreeIPA
      ansible.builtin.copy:
        content: |
          search otus.lan
          nameserver 192.168.57.10
        dest: /etc/resolv.conf
        owner: root
        group: root
        mode: '0644'

    - name: Flush handlers (restart NetworkManager now)
      ansible.builtin.meta: flush_handlers

    - name: Verify DNS resolution works
      ansible.builtin.command: getent hosts ipa.otus.lan
      register: dns_check
      changed_when: false
      failed_when: "'192.168.57.10' not in dns_check.stdout"

    - name: Enroll client to IPA domain
      include_role:
        name: freeipa.ansible_freeipa.ipaclient

  handlers:
    - name: restart NetworkManager
      ansible.builtin.systemd:
        name: NetworkManager
        state: restarted
```

Создание `ansible/ssh_keys.yml`:
```
zenhert@linpro:~/freeipa-lab$ nano ansible/ssh_keys.yml
zenhert@linpro:~/freeipa-lab$ cat ansible/ssh_keys.yml
---
- name: Create user and setup SSH key authentication
  hosts: ipaserver
  become: yes
  vars:
    ipa_admin_password: "otus2022"
    otus_user_password: "OtusPass123"

  tasks:
    - name: Ensure user otus-user exists
      ipa_user:
        name: otus-user
        first: Otus
        last: User
        password: "{{ otus_user_password }}"
        ipaadmin_password: "{{ ipa_admin_password }}"
        state: present

    - name: Generate SSH key for otus-user on server (temporary)
      openssh_keypair:
        path: /tmp/otus-user_id_rsa
        type: rsa
        size: 2048
        force: yes

    - name: Read public key
      slurp:
        src: /tmp/otus-user_id_rsa.pub
      register: otus_pubkey

    - name: Create ID View for SSH keys
      ipaidview:
        name: ssh_key_view
        ipaadmin_password: "{{ ipa_admin_password }}"
        state: present

    - name: Apply SSH key to otus-user in ID View
      ipaidoverrideuser:
        ipaadmin_password: "{{ ipa_admin_password }}"
        idview: ssh_key_view
        anchor: otus-user
        sshpubkey:
          - "{{ otus_pubkey.content | b64decode }}"
        state: present

    - name: Apply ID View to clients
      ipaidview:
        ipaadmin_password: "{{ ipa_admin_password }}"
        name: ssh_key_view
        host:
          - client1.otus.lan
          - client2.otus.lan
        action: member

  post_tasks:
    - name: Configure sshd to use SSSD for authorized keys
      copy:
        dest: /etc/ssh/sshd_config.d/99-ipa-ssh-keys.conf
        content: |
          PubkeyAuthentication yes
          AuthorizedKeysCommand /usr/bin/sss_ssh_authorizedkeys
          AuthorizedKeysCommandUser nobody
      delegate_to: "{{ item }}"
      loop: "{{ groups['ipaclients'] }}"

    - name: Restart sshd on clients
      service:
        name: sshd
        state: restarted
      delegate_to: "{{ item }}"
      loop: "{{ groups['ipaclients'] }}"
```

Создание `ansible/create_user.yml`:
```
zenhert@linpro:~/freeipa-lab$ nano ansible/create_user.yml
zenhert@linpro:~/freeipa-lab$ cat ansible/create_user.yml
---
- name: Create FreeIPA User
  hosts: ipaserver
  become: yes
  tasks:
    - name: Install python3-pexpect (needed for expect module)
      dnf:
        name: python3-pexpect
        state: present

    - name: Kinit as admin
      command: kinit -kt /root/admin.keytab admin
      changed_when: false

    - name: Create user otus-user
      ansible.builtin.expect:
        command: ipa user-add otus-user --first=Otus --last=User --password
        responses:
          "Password:": "OtusPass123"
          "Enter Password again to verify:": "OtusPass123"
      register: user_add
      changed_when: "'Added user' in user_add.stdout"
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

Создание тестового пользователя:
```
zenhert@linpro:~/freeipa-lab$ ansible-playbook ansible/create_user.yml
PLAY RECAP ******************************************************************************************************************************************************************************************
ipa.otus.lan               : ok=4    changed=2    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
zenhert@linpro:~/freeipa-lab$ vagrant ssh ipa.otus.lan -c "sudo kinit -kt /root/admin.keytab admin && sudo ipa user-find otus-user"
--------------
1 user matched
--------------
  User login: otus-user
  First name: Otus
  Last name: User
  Home directory: /home/otus-user
  Login shell: /bin/sh
  Principal name: otus-user@OTUS.LAN
  Principal alias: otus-user@OTUS.LAN
  Email address: otus-user@otus.lan
  UID: 994800003
  GID: 994800003
  Account disabled: False
----------------------------
Number of entries returned 1
----------------------------
```

Подключение клиентов:
```
чык-чырык
```

Настройка SSH-ключей:
```

```
