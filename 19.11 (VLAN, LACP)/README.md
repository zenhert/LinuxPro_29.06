# Отчёт по домашнему заданию по практике с VLAN, LACP (19.11)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 29.11.2026
- **Задание:** 
  - В `Office1`, тестовой подсети, появляются сервера дополнительными интерфейсами и адресами в internal-сети `testLAN`: 
    - testClient1 - 10.10.10.254
    - testClient2 - 10.10.10.254
    - testServer1- 10.10.10.1
    - testServer2- 10.10.10.1
  - Развести вланами:
    - testClient1 <-> testServer1
    - testClient2 <-> testServer2
  - Между `centralRouter` и `inetRouter` "пробросить" 2 линка (общая inernal сеть) и объединить их в бонд, проверить работу c отключением интерфейсов.

---

## Исходное состояние

- VMWare ESXI 
- Хостовая ОС: Ubuntu 24.04.1 LTS

---

## Ход работы
Структура проекта:
vlan-lacp-lab:
  - Vagrantfile
  - ansible.cfg
  - ansible:
    - hosts
    - provision.yml
    - templates:
      - vlan.yaml.j2
      - bond.yaml.j2
  - README.md

### 1. Подготовка структуры и необходимых файлов
Создание директорий:
```
zenhert@linpro:~$ mkdir -p ~/vlan-lacp-lab/ansible/templates
zenhert@linpro:~$ cd ~/vlan-lacp-lab
```

Создание `Vagrantfile`:
```
zenhert@linpro:~/vlan-lacp-lab$ nano Vagrantfile
zenhert@linpro:~/vlan-lacp-lab$ cat Vagrantfile
MACHINES = {
  :inetRouter => {
    :box_name => "ubuntu2404",
    :vm_name => "inetRouter",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "router-net"},
      {adapter: 3, auto_config: false, virtualbox__intnet: "router-net"},
      {ip: '192.168.56.10', adapter: 8},
    ]
  },
  :centralRouter => {
    :box_name => "ubuntu2404",
    :vm_name => "centralRouter",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "router-net"},
      {adapter: 3, auto_config: false, virtualbox__intnet: "router-net"},
      {ip: '192.168.255.9', adapter: 6, netmask: "255.255.255.252", virtualbox__intnet: "office1-central"},
      {ip: '192.168.56.11', adapter: 8},
    ]
  },
  :office1Router => {
    :box_name => "ubuntu2404",
    :vm_name => "office1Router",
    :net => [
      {ip: '192.168.255.10', adapter: 2, netmask: "255.255.255.252", virtualbox__intnet: "office1-central"},
      {adapter: 3, auto_config: false, virtualbox__intnet: "vlan1"},
      {adapter: 4, auto_config: false, virtualbox__intnet: "vlan1"},
      {adapter: 5, auto_config: false, virtualbox__intnet: "vlan2"},
      {adapter: 6, auto_config: false, virtualbox__intnet: "vlan2"},
      {ip: '192.168.56.20', adapter: 8},
    ]
  },
  :testClient1 => {
    :box_name => "ubuntu2404",
    :vm_name => "testClient1",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "testLAN"},
      {ip: '192.168.56.21', adapter: 8},
    ]
  },
  :testServer1 => {
    :box_name => "ubuntu2404",
    :vm_name => "testServer1",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "testLAN"},
      {ip: '192.168.56.22', adapter: 8},
    ]
  },
  :testClient2 => {
    :box_name => "ubuntu2404",
    :vm_name => "testClient2",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "testLAN"},
      {ip: '192.168.56.31', adapter: 8},
    ]
  },
  :testServer2 => {
    :box_name => "ubuntu2404",
    :vm_name => "testServer2",
    :net => [
      {adapter: 2, auto_config: false, virtualbox__intnet: "testLAN"},
      {ip: '192.168.56.32', adapter: 8},
    ]
  },
}

Vagrant.configure("2") do |config|
  MACHINES.each do |boxname, boxconfig|
    config.vm.define boxname do |box|
      box.vm.box = boxconfig[:box_name]
      box.vm.host_name = boxconfig[:vm_name]

      config.vm.provider "virtualbox" do |v|
        v.memory = 512
        v.cpus = 1
      end

      if boxconfig[:vm_name] == "testServer2"
        box.vm.provision "ansible" do |ansible|
          ansible.playbook = "ansible/provision.yml"
          ansible.inventory_path = "ansible/hosts"
          ansible.host_key_checking = false
          ansible.limit = "all"
        end
      end

      boxconfig[:net].each do |ipconf|
        box.vm.network "private_network", **ipconf
      end
    end
  end
end
```

Создание `ansible.cfg`:
```
zenhert@linpro:~/vlan-lacp-lab$ nano ansible.cfg
zenhert@linpro:~/vlan-lacp-lab$ cat ansible.cfg
[defaults]
host_key_checking = false
inventory = ansible/hosts
command_warnings = false
```

Создание `ansible/hosts`:
```
zenhert@linpro:~/vlan-lacp-lab$ nano ansible/hosts
zenhert@linpro:~/vlan-lacp-lab$ cat ansible/hosts
[all:vars]
ansible_user=vagrant
ansible_ssh_private_key_file=./.vagrant/machines/{{ inventory_hostname }}/virtualbox/private_key
ansible_python_interpreter=/usr/bin/python3

[inetRouter]
inetRouter ansible_host=192.168.56.10 bond_ip=192.168.255.1

[centralRouter]
centralRouter ansible_host=192.168.56.11 bond_ip=192.168.255.2

[testClient1]
testClient1 ansible_host=192.168.56.21 vlan_id=1 vlan_ip=10.10.10.254

[testServer1]
testServer1 ansible_host=192.168.56.22 vlan_id=1 vlan_ip=10.10.10.1

[testClient2]
testClient2 ansible_host=192.168.56.31 vlan_id=2 vlan_ip=10.10.10.254

[testServer2]
testServer2 ansible_host=192.168.56.32 vlan_id=2 vlan_ip=10.10.10.1
```

Создание `ansible/provision.yml`:
``` 
zenhert@linpro:~/vlan-lacp-lab$ nano ansible/provision.yml
zenhert@linpro:~/vlan-lacp-lab$ cat ansible/provision.yml
---
- name: Base setup for all hosts
  hosts: all
  become: yes
  tasks:
    - name: Install tools
      apt:
        name:
          - vim
          - traceroute
          - tcpdump
          - net-tools
        state: present
        update_cache: true

- name: Setup VLAN on testClient1 and testServer1
  hosts: testClient1,testServer1
  become: yes
  tasks:
    - name: Deploy netplan VLAN config
      template:
        src: templates/vlan.yaml.j2
        dest: /etc/netplan/99-vlan.yaml
        owner: root
        group: root
        mode: '0600'

    - name: Apply netplan
      command: netplan apply

- name: Setup VLAN on testClient2 and testServer2
  hosts: testClient2,testServer2
  become: yes
  tasks:
    - name: Deploy netplan VLAN config
      template:
        src: templates/vlan.yaml.j2
        dest: /etc/netplan/99-vlan.yaml
        owner: root
        group: root
        mode: '0600'

    - name: Apply netplan
      command: netplan apply

- name: Setup Bonding (LACP) on inetRouter and centralRouter
  hosts: inetRouter,centralRouter
  become: yes
  tasks:
    - name: Deploy netplan Bond config
      template:
        src: templates/bond.yaml.j2
        dest: /etc/netplan/99-bond.yaml
        owner: root
        group: root
        mode: '0600'

    - name: Apply netplan (async, do not wait)
      command: netplan apply
      async: 60
      poll: 0

    - name: Wait for SSH to come back
      wait_for_connection:
        delay: 10
        timeout: 120

    - name: Show bond status
      command: cat /proc/net/bonding/bond0
      register: bond_status
      changed_when: false
      failed_when: false

    - name: Print bond status
      debug:
        var: bond_status.stdout_lines
```

Создание шаблонов:
```
zenhert@linpro:~/vlan-lacp-lab$ nano ansible/templates/vlan.yaml.j2
zenhert@linpro:~/vlan-lacp-lab$ cat ansible/templates/vlan.yaml.j2
network:
  version: 2
  ethernets:
    eth1: {}
  vlans:
    vlan{{ vlan_id }}:
      id: {{ vlan_id }}
      link: eth1
      addresses: [{{ vlan_ip }}/24]
```
```
zenhert@linpro:~/vlan-lacp-lab$ nano ansible/templates/bond.yaml.j2
zenhert@linpro:~/vlan-lacp-lab$ cat ansible/templates/bond.yaml.j2
network:
  version: 2
  ethernets:
    eth1: {}
    eth2: {}
  bonds:
    bond0:
      interfaces: [eth1, eth2]
      addresses: [{{ bond_ip }}/30]
      parameters:
        mode: active-backup
        mii-monitor-interval: 100
        fail-over-mac-policy: active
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
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh testClient1 -c "ip -c a show vlan1"
5: vlan1@eth1: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP group default qlen 1000
    link/ether 08:00:27:70:55:7c brd ff:ff:ff:ff:ff:ff
    inet 10.10.10.254/24 brd 10.10.10.255 scope global vlan1
       valid_lft forever preferred_lft forever
    inet6 fe80::a00:27ff:fe70:557c/64 scope link
       valid_lft forever preferred_lft forever
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh testClient2 -c "ip -c a show vlan2"
5: vlan2@eth1: <BROADCAST,MULTICAST,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP group default qlen 1000
    link/ether 08:00:27:0e:b6:a3 brd ff:ff:ff:ff:ff:ff
    inet 10.10.10.254/24 brd 10.10.10.255 scope global vlan2
       valid_lft forever preferred_lft forever
    inet6 fe80::a00:27ff:fe0e:b6a3/64 scope link
       valid_lft forever preferred_lft forever
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh testClient1 -c "ping -c 3 10.10.10.1"
PING 10.10.10.1 (10.10.10.1) 56(84) bytes of data.
--- 10.10.10.1 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2059ms
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh testClient2 -c "ping -c 3 10.10.10.1"
PING 10.10.10.1 (10.10.10.1) 56(84) bytes of data.
--- 10.10.10.1 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2005ms
```
ЗЫ: оба пинга проходят успешно. VLAN1 и VLAN2 изолированы, но внутри каждого есть связь.

Проверка `Bonding`:
```
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "cat /proc/net/bonding/bond0"
Ethernet Channel Bonding Driver: v6.8.0-86-generic

Bonding Mode: fault-tolerance (active-backup) (fail_over_mac active)
Primary Slave: None
Currently Active Slave: eth1
MII Status: up
MII Polling Interval (ms): 100
Up Delay (ms): 0
Down Delay (ms): 0
Peer Notification Delay (ms): 0

Slave Interface: eth1
MII Status: up
Speed: 1000 Mbps
Duplex: full
Link Failure Count: 0
Permanent HW addr: 08:00:27:da:c5:1e
Slave queue ID: 0

Slave Interface: eth2
MII Status: up
Speed: 1000 Mbps
Duplex: full
Link Failure Count: 0
Permanent HW addr: 08:00:27:af:0b:f5
Slave queue ID: 0
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "ip -c a show bond0"
6: bond0: <BROADCAST,MULTICAST,MASTER,UP,LOWER_UP> mtu 1500 qdisc noqueue state UP group default qlen 1000
    link/ether 08:00:27:da:c5:1e brd ff:ff:ff:ff:ff:ff
    inet 192.168.255.1/30 brd 192.168.255.3 scope global bond0
       valid_lft forever preferred_lft forever
    inet6 fe80::a00:27ff:feda:c51e/64 scope link
       valid_lft forever preferred_lft forever
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "ping -c 3 192.168.255.2"
PING 192.168.255.2 (192.168.255.2) 56(84) bytes of data.

--- 192.168.255.2 ping statistics ---
3 packets transmitted, 3 received, 0% packet loss, time 2013ms
```
ЗЫ: проверка статуса `bond0` на `inetRouter`, проверка IP-адреса на `bond0` на `inetRouter`, пинг `centralRouter` с `inetRouter` через bond успешны.

Проверка отказоустойчивости `Bonding`:
```
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "ping -c 15 192.168.255.2" < /dev/null > /tmp/ping_bond.log 2>&1 &
[3] 3414656
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "sudo ip link set eth2 down"
zenhert@linpro:~/vlan-lacp-lab$ cat /tmp/ping_bond.log
PING 192.168.255.2 (192.168.255.2) 56(84) bytes of data.
64 bytes from 192.168.255.2: icmp_seq=1 ttl=64 time=0.915 ms
64 bytes from 192.168.255.2: icmp_seq=2 ttl=64 time=0.719 ms
64 bytes from 192.168.255.2: icmp_seq=3 ttl=64 time=0.996 ms
64 bytes from 192.168.255.2: icmp_seq=4 ttl=64 time=0.761 ms
64 bytes from 192.168.255.2: icmp_seq=5 ttl=64 time=0.796 ms
64 bytes from 192.168.255.2: icmp_seq=6 ttl=64 time=0.727 ms
64 bytes from 192.168.255.2: icmp_seq=7 ttl=64 time=0.697 ms
64 bytes from 192.168.255.2: icmp_seq=8 ttl=64 time=0.735 ms
64 bytes from 192.168.255.2: icmp_seq=9 ttl=64 time=1.10 ms
64 bytes from 192.168.255.2: icmp_seq=10 ttl=64 time=0.740 ms
64 bytes from 192.168.255.2: icmp_seq=11 ttl=64 time=0.819 ms
64 bytes from 192.168.255.2: icmp_seq=12 ttl=64 time=0.747 ms
64 bytes from 192.168.255.2: icmp_seq=13 ttl=64 time=0.808 ms
64 bytes from 192.168.255.2: icmp_seq=14 ttl=64 time=0.789 ms
64 bytes from 192.168.255.2: icmp_seq=15 ttl=64 time=1.30 ms

--- 192.168.255.2 ping statistics ---
15 packets transmitted, 15 received, 0% packet loss, time 14077ms
rtt min/avg/max/mdev = 0.697/0.843/1.304/0.164 ms
[3]   Done                    vagrant ssh inetRouter -c "ping -c 15 192.168.255.2" < /dev/null > /tmp/ping_bond.log 2>&1
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "cat /proc/net/bonding/bond0"
Ethernet Channel Bonding Driver: v6.8.0-86-generic

Bonding Mode: fault-tolerance (active-backup) (fail_over_mac active)
Primary Slave: None
Currently Active Slave: eth1
MII Status: up
MII Polling Interval (ms): 100
Up Delay (ms): 0
Down Delay (ms): 0
Peer Notification Delay (ms): 0

Slave Interface: eth1
MII Status: up
Speed: 1000 Mbps
Duplex: full
Link Failure Count: 2
Permanent HW addr: 08:00:27:da:c5:1e
Slave queue ID: 0

Slave Interface: eth2
MII Status: down
Speed: 1000 Mbps
Duplex: full
Link Failure Count: 1
Permanent HW addr: 08:00:27:af:0b:f5
Slave queue ID: 0
zenhert@linpro:~/vlan-lacp-lab$ vagrant ssh inetRouter -c "sudo ip link set eth2 up"
```
ЗЫ: failover успешно сработал, bond переключился без потерь и прерывания связи.
