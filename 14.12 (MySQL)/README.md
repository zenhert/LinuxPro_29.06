# Отчёт по домашнему заданию по практике с MySQL (14.12)

- **Автор:** Павлов Сергей
- **Дата выполнения:** 15.12.2026
- **Задание:** 
  - Развернуть базу `bet` на мастере и настроить GTID-репликацию так, чтобы реплицировались только таблицы `bookmaker`, `competition`, `market`, `odds`, `outcome`. Таблицы `events_on_demand` и `v_same_event` должны игнорироваться репликацией.

---

## Исходное состояние

- VMWare ESXI 
- Хостовая ОС: Ubuntu 24.04.1 LTS

---

## Ход работы
Структура проекта:
mysql-repl/
  - Vagrantfile
  - ansible.cfg
  - ansible:
    - hosts
    - provision.yml
    - files:
      - bet.dmp

ЗЫ: в методичке используется Percona Server 5.7, который уже EOL и для Ubunty 24.04 пакетов не имеет. Будет использован MySQL 8.0 из стандартных репозиториев, GTID там поддерживается из коробки, синтаксис репликации практически тот же. 

### 1. Подготовка структуры и необходимых файлов
Создание директорий:
```
zenhert@linpro:~$ mkdir -p ~/mysql-repl/ansible/files
zenhert@linpro:~$ cd ~/mysql-repl
```

Создание `Vagrantfile`:
```
zenhert@linpro:~/mysql-repl$ nano Vagrantfile
zenhert@linpro:~/mysql-repl$ cat Vagrantfile
Vagrant.configure("2") do |config|
  config.vm.box = "ubuntu2404"

  config.vm.define "master" do |m|
    m.vm.hostname = "master.otus"
    m.vm.network "private_network", ip: "192.168.56.150"
    m.vm.provider "virtualbox" do |vb|
      vb.memory = 2048
      vb.cpus = 1
    end
  end

  config.vm.define "slave" do |s|
    s.vm.hostname = "slave.otus"
    s.vm.network "private_network", ip: "192.168.56.151"
    s.vm.provider "virtualbox" do |vb|
      vb.memory = 2048
      vb.cpus = 1
    end

    s.vm.provision "ansible" do |ansible|
      ansible.playbook = "ansible/provision.yml"
      ansible.inventory_path = "ansible/hosts"
      ansible.host_key_checking = false
      ansible.limit = "all"
    end
  end
end
```

Создание `ansible.cfg`:
```
zenhert@linpro:~/mysql-repl$ nano ansible.cfg
zenhert@linpro:~/mysql-repl$ cat ansible.cfg
[defaults]
host_key_checking = false
inventory = ansible/hosts
command_warnings = false
```

Создание `ansible/hosts`:
```
zenhert@linpro:~/mysql-repl$ nano ansible/hosts
zenhert@linpro:~/mysql-repl$ cat ansible/hosts
[master]
master ansible_host=192.168.56.150 ansible_user=vagrant ansible_ssh_private_key_file=./.vagrant/machines/master/virtualbox/private_key

[slave]
slave ansible_host=192.168.56.151 ansible_user=vagrant ansible_ssh_private_key_file=./.vagrant/machines/slave/virtualbox/private_key
```

Создание `ansible/files/bet.dmp`:
``` 
zenhert@linpro:~/mysql-repl$ nano ansible/files/bet.dmp
zenhert@linpro:~/mysql-repl$ cat ansible/files/bet.dmp
-- bet.dmp
CREATE DATABASE IF NOT EXISTS bet;
USE bet;

DROP TABLE IF EXISTS bookmaker;
CREATE TABLE bookmaker (
  id INT NOT NULL AUTO_INCREMENT,
  bookmaker_name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO bookmaker (id, bookmaker_name) VALUES
  (3, 'unibet'), (4, 'betway'), (5, 'bwin'), (6, 'ladbrokes');

DROP TABLE IF EXISTS competition;
CREATE TABLE competition (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO competition (id, name) VALUES (1, 'Premier League'), (2, 'Champions League');

DROP TABLE IF EXISTS market;
CREATE TABLE market (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO market (id, name) VALUES (1, '1X2'), (2, 'Total');

DROP TABLE IF EXISTS odds;
CREATE TABLE odds (
  id INT NOT NULL AUTO_INCREMENT,
  market_id INT NOT NULL,
  value DECIMAL(6,2) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO odds (id, market_id, value) VALUES (1, 1, 1.85), (2, 1, 3.40);

DROP TABLE IF EXISTS outcome;
CREATE TABLE outcome (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO outcome (id, name) VALUES (1, 'Home'), (2, 'Draw'), (3, 'Away');

DROP TABLE IF EXISTS events_on_demand;
CREATE TABLE events_on_demand (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO events_on_demand (id, name) VALUES (1, 'Event on demand');

DROP TABLE IF EXISTS v_same_event;
CREATE TABLE v_same_event (
  id INT NOT NULL AUTO_INCREMENT,
  name VARCHAR(64) NOT NULL,
  PRIMARY KEY (id)
) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;

INSERT INTO v_same_event (id, name) VALUES (1, 'Same event');
```

Создание `ansible/provision.yml`:
```
zenhert@linpro:~/mysql-repl$ nano ansible/provision.yml
zenhert@linpro:~/mysql-repl$ cat ansible/provision.yml
---
- name: Prepare MySQL master
  hosts: master
  become: yes
  tasks:
    - name: Install mysql-server
      apt:
        name: mysql-server
        state: present
        update_cache: true

    - name: Comment out bind-address in default mysqld.cnf
      replace:
        path: /etc/mysql/mysql.conf.d/mysqld.cnf
        regexp: '^bind-address\s*=.*$'
        replace: '#bind-address = 127.0.0.1'
      notify: restart mysql

    - name: Deploy master MySQL config
      copy:
        dest: /etc/mysql/mysql.conf.d/zz-replication.cnf
        content: |
          [mysqld]
          server-id=1
          log_bin=mysql-bin
          binlog_format=ROW
          gtid_mode=ON
          enforce_gtid_consistency=ON
          bind-address=0.0.0.0
        mode: '0644'
      notify: restart mysql

    - name: Flush handlers
      meta: flush_handlers

    - name: Ensure mysql is running and enabled
      systemd:
        name: mysql
        state: started
        enabled: yes

    - name: Copy bet dump to master
      copy:
        src: files/bet.dmp
        dest: /tmp/bet.dmp
        mode: '0644'

    - name: Check if bet database exists
      command: mysql -N -e "SHOW DATABASES LIKE 'bet'"
      register: bet_db_exists
      changed_when: false

    - name: Import bet dump
      shell: mysql < /tmp/bet.dmp
      when: bet_db_exists.stdout == ""

    - name: Create replication user
      shell: |
        mysql -e "CREATE USER IF NOT EXISTS 'repl'@'%' IDENTIFIED WITH mysql_native_password BY '!OtusLinux2018';"
        mysql -e "GRANT REPLICATION SLAVE ON *.* TO 'repl'@'%';"
        mysql -e "FLUSH PRIVILEGES;"
      changed_when: true

    - name: Show master status
      shell: mysql -e "SHOW MASTER STATUS\G"
      register: master_status
      changed_when: false

    - name: Print master status
      debug:
        var: master_status.stdout_lines

  handlers:
    - name: restart mysql
      systemd:
        name: mysql
        state: restarted


- name: Prepare MySQL slave
  hosts: slave
  become: yes
  tasks:
    - name: Install mysql-server
      apt:
        name: mysql-server
        state: present
        update_cache: true

    - name: Comment out bind-address in default mysqld.cnf
      replace:
        path: /etc/mysql/mysql.conf.d/mysqld.cnf
        regexp: '^bind-address\s*=.*$'
        replace: '#bind-address = 127.0.0.1'
      notify: restart mysql

    - name: Deploy slave MySQL config
      copy:
        dest: /etc/mysql/mysql.conf.d/zz-replication.cnf
        content: |
          [mysqld]
          server-id=2
          log_bin=mysql-bin
          binlog_format=ROW
          gtid_mode=ON
          enforce_gtid_consistency=ON
          bind-address=0.0.0.0
          relay-log=relay-bin
          read_only=ON
          replicate-ignore-table=bet.events_on_demand
          replicate-ignore-table=bet.v_same_event
        mode: '0644'
      notify: restart mysql

    - name: Flush handlers
      meta: flush_handlers

    - name: Ensure mysql is running and enabled
      systemd:
        name: mysql
        state: started
        enabled: yes

    - name: Wait for master MySQL to be reachable
      wait_for:
        host: 192.168.56.150
        port: 3306
        delay: 2
        timeout: 60

    - name: Configure replication source and filters
      shell: |
        mysql -e "STOP REPLICA;" || true
        mysql -e "RESET REPLICA ALL;" || true
        mysql -e "CHANGE REPLICATION FILTER REPLICATE_IGNORE_TABLE = (bet.events_on_demand, bet.v_same_event);"
        mysql -e "CHANGE REPLICATION SOURCE TO SOURCE_HOST='192.168.56.150', SOURCE_PORT=3306, SOURCE_USER='repl', SOURCE_PASSWORD='!OtusLinux2018', SOURCE_AUTO_POSITION=1, GET_SOURCE_PUBLIC_KEY=1;"
        mysql -e "START REPLICA;"
      changed_when: true

    - name: Wait for replication to start
      pause:
        seconds: 3

    - name: Show replica status
      shell: mysql -e "SHOW REPLICA STATUS\G"
      register: slave_status
      changed_when: false

    - name: Print replica status
      debug:
        var: slave_status.stdout_lines

  handlers:
    - name: restart mysql
      systemd:
        name: mysql
        state: restarted


- name: Insert test rows on master
  hosts: master
  become: yes
  tasks:
    - name: Insert rows (one replicated, one ignored)
      shell: |
        mysql -e "USE bet; INSERT IGNORE INTO bookmaker (id, bookmaker_name) VALUES (1, '1xbet');"
        mysql -e "USE bet; INSERT IGNORE INTO events_on_demand (id, name) VALUES (2, 'ignored event');"
      changed_when: true


- name: Verify replication on slave
  hosts: slave
  become: yes
  tasks:
    - name: Wait a few seconds for replication
      pause:
        seconds: 3

    - name: Show tables on slave
      shell: mysql -e "SHOW TABLES FROM bet;"
      register: slave_tables
      changed_when: false

    - name: Print tables on slave
      debug:
        var: slave_tables.stdout_lines

    - name: Show bookmaker rows on slave
      shell: mysql -e "SELECT * FROM bet.bookmaker;"
      register: slave_bookmaker
      changed_when: false

    - name: Print bookmaker rows on slave
      debug:
        var: slave_bookmaker.stdout_lines

    - name: Try to select ignored table (must fail)
      shell: mysql -e "SELECT * FROM bet.events_on_demand;"
      register: ignored_check
      failed_when: false
      changed_when: false

    - name: Print ignored table error
      debug:
        var: ignored_check.stderr_lines
```

### 2. Запуск стенда и проверка
Запуск стенда:
```
zenhert@linpro:~/mysql-repl$ vagrant up
Bringing machine 'master' up with 'virtualbox' provider...
Bringing machine 'slave' up with 'virtualbox' provider...

PLAY RECAP *********************************************************************
master                     : ok=14   changed=8    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
slave                      : ok=19   changed=5    unreachable=0    failed=0    skipped=0    rescued=0    ignored=0
```

Проверка мастера и фильтрации:
```
zenhert@linpro:~/mysql-repl$ vagrant ssh master -c "sudo mysql -e 'SHOW MASTER STATUS\G'"
*************************** 1. row ***************************
             File: mysql-bin.000001
         Position: 7507
     Binlog_Do_DB:
 Binlog_Ignore_DB:
Executed_Gtid_Set: a291afb1-f8b4-11f1-95e1-080027f8c2eb:1-27

zenhert@linpro:~/mysql-repl$ vagrant ssh master -c "sudo mysql -e 'SELECT * FROM bet.bookmaker;'"
+----+----------------+
| id | bookmaker_name |
+----+----------------+
|  1 | 1xbet          |
|  3 | unibet         |
|  4 | betway         |
|  5 | bwin           |
|  6 | ladbrokes      |
+----+----------------+
```

Проверка слейва и репликации:
```
zenhert@linpro:~/mysql-repl$ vagrant ssh slave -c "sudo mysql -e 'SHOW REPLICA STATUS\G' | grep -E 'Replica_IO_Running|Replica_SQL_Running|Replicate_Ignore_Table|Executed_Gtid_Set'"
           Replica_IO_Running: Yes
          Replica_SQL_Running: Yes
       Replicate_Ignore_Table: bet.events_on_demand,bet.v_same_event
    Replica_SQL_Running_State: Replica has read all relay log; waiting for more updates
            Executed_Gtid_Set: a291afb1-f8b4-11f1-95e1-080027f8c2eb:1-27

zenhert@linpro:~/mysql-repl$ vagrant ssh slave -c "sudo mysql -e 'SHOW TABLES FROM bet;'"
+---------------+
| Tables_in_bet |
+---------------+
| bookmaker     |
| competition   |
| market        |
| odds          |
| outcome       |
+---------------+

zenhert@linpro:~/mysql-repl$ vagrant ssh slave -c "sudo mysql -e 'SELECT * FROM bet.bookmaker;'"
+----+----------------+
| id | bookmaker_name |
+----+----------------+
|  1 | 1xbet          |
|  3 | unibet         |
|  4 | betway         |
|  5 | bwin           |
|  6 | ladbrokes      |
+----+----------------+

zenhert@linpro:~/mysql-repl$ vagrant ssh slave -c "sudo mysql -e 'SELECT * FROM bet.events_on_demand;'"
ERROR 1146 (42S02) at line 1: Table 'bet.events_on_demand' doesn't exist
```
ЗЫ: таблица отсутствует на слейве, фильтрация работает.