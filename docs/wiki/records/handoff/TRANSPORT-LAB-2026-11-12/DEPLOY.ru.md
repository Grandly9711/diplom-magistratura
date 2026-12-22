# Развёртывание на новой Debian 13

<details>
<summary>На других языках</summary>

**Русский** · [English](DEPLOY.en.md) · [简体中文](DEPLOY.zh-CN.md)

</details>

<a id="развёртывание-на-новой-debian-13"></a>

Команды ниже предназначены для подготовленного нового хоста и его синтетических гостей. Живой запуск и проверка правил имеют статус `NOT RUN`.

<a id="дистрибутивы-и-подлинность"></a>

## Дистрибутивы и подлинность

| Образ или пакет | Что получить и как проверить |
| --- | --- |
| Хост Debian 13 amd64 | Официальный Debian ISO, `SHA512SUMS` и `SHA512SUMS.sign` того же выпуска. Сверить подлинность ключа Debian CD по официальной инструкции, проверить подпись файла сумм, затем точный SHA-512 ISO. [Образы Debian](https://www.debian.org/distrib/netinst) · [Проверка образов](https://www.debian.org/CD/verify) |
| Whonix-Gateway и Whonix-Workstation | Официальный стабильный архив KVM amd64 с обоими QCOW2 и XML. Проверить OpenPGP-подпись архива по опубликованному ключу либо signify-подпись файла сумм и SHA-512 архива. Импортировать XML из того же проверенного архива. [Релиз для KVM](https://www.whonix.org/wiki/KVM) · [Подлинность Whonix](https://www.whonix.org/wiki/Verify_the_images) |
| Две Debian VM и `i2pd` | Debian 13 amd64 с проверенным установочным ISO. Для установки Lab без uplink подготовить полный установочный носитель или автономный набор пакетов. Для Gateway и независимого I2P-узла взять `i2pd` из подписанного Debian APT, сохранив версию и проверив метаданные и хеши пакетов. Для начальной загрузки роутера подготовить подписанный SU3 с проверенным источником и актуальными RouterInfo. [Пакет Debian](https://packages.debian.org/trixie/i2pd) · [Семена I2P](https://i2p.net/en/docs/misc/reseed/) |
| A′, образы контейнеров и зависимости | Закреплённая Git-ревизия, проверенные версии toolchain, бинарники и OCI по дайджест. Импортировать на только для чтения носителе. Внутри Lab использовать отдельные локальные хранилища и синтетические PKI, release, Witness и outcome identities. |

В журнал подготовки внести точные имена релизов и файлов, отпечатки подписывающих ключей, дайджест, версию KVM/libvirt, `passt`, nftables, i2pd и источники пакетов. Владелец проверяет обновления и доверенную цепочку для фактически выбранного выпуска.

<a id="подготовка-гипервизора"></a>

## Подготовка гипервизора

1. На новом хосте проверить аппаратную виртуализацию и `/dev/kvm`. Установить из Debian QEMU/KVM, libvirt, virt-manager, nftables и поддерживаемый `passt` для Whonix. Проверить `virt-host-validate qemu` и действующие профили AppArmor. Отказ `passt` из-за профиля безопасности останавливает Tor-проверку до выбора совместимой конфигурации. [кто такой KVM](https://www.whonix.org/wiki/KVM)
2. Выделить Whonix отдельный непривилегированный UID с доступом к KVM и собственному `qemu:///session`. Исключить из аккаунта доступ к системному libvirt, рабочему Docker, секретам и SSH-agent. Для I2P использовать локальный административный `qemu:///system`. Сохранить и сверить существующий ruleset хоста.
3. Сверить физический uplink и все маршруты IPv4/IPv6, адреса хоста, мосты, VLAN, VPN и LAN. Резервировать имена сетей, MAC, TAP и loopback-порты. Предлагаемые подсети I2P сверить с фактическими маршрутами до определения сетей. При конфликте согласованно заменить адреса в XML, networkd, nftables и SAM.
4. Для обеих пар задать дисковые лимиты. Начальный размер для Gateway — 2 vCPU, 2 GiB RAM и 16 GiB диска, для Lab — 2–4 vCPU, 4–8 GiB RAM и 32 GiB. Для Whonix сверить лимиты с импортированным образом и форматом QCOW2. Оставить локальную консоль, отключить общие папки, SPICE clipboard/filetransfer, drag-and-drop, USB redirection, host devices, проброс SSH-agent, гостевые управляющие каналы и доступ к host Docker socket. Установочный носитель снять перед измерениями. Автозапуск VM выключить.

<a id="параметры-шаблонов"></a>

### Параметры шаблонов

Копировать шаблоны в отдельный каталог подготовки нового хоста. Подставить согласованные значения и проверить отсутствие маркеров в копиях. Таблицы применяются по именам стенда. Проверить их приоритеты в полном ruleset и отсутствие других правил DNAT для гостей. `accept` одной base chain допускает проверку следующими цепочками. [Семантика nftables](https://netfilter.org/projects/nftables/manpage.html)

| Маркер | Значение при развёртывании |
| --- | --- |
| `@WHONIX_UID@` | Фактический числовой UID отдельной сессии Whonix. Проверить владельца сокетов QEMU и passt. |
| `@TOR_UPLINK_IF@`, `@I2P_UPLINK_IF@` | Фактические разрешённые внешние интерфейсы хоста. Для I2P использовать одно значение в NAT XML и nftables. |
| `@TOR_BLOCK_V4@`, `@I2P_BLOCK_V4@` | Списки фактических адресов и CIDR хоста, LAN, VPN, management и контрольных сервисов в формате nft set. Включить глобально маршрутизируемые локальные диапазоны. Для Tor включить IP независимой HTTPS-цели, чтобы прямой маршрут к ней блокировался. Для I2P включить адреса clearnet canary и management. У самого I2P backend остаётся только loopback. |
| `@TOR_GUEST_LAN_IF@` | Имя внутренней NIC в Whonix-Gateway по сопоставлению с XML. |
| `@I2P_RESEED_SU3@` | Абсолютный локальный путь к одобренному подписанному SU3 внутри Gateway. |

Скомплектовать разрешённые значения заранее. До запуска `virt-xml-validate <file> network` проверяет файлы сетей, `virt-xml-validate <file> domain` — собранные XML доменов, `nft --check -f <file>` — отрендеренные таблицы на новом хосте. Результат проверки файлов дополнить фактическим трафиком и счётчиками из матрицы. Принадлежность внешнего трафика к Tor или I2P и попытки зашифрованного DNS проверить по трассе процесса, сокетам шлюза и журналам цели. [Проверка XML libvirt](https://libvirt.org/manpages/virt-xml-validate.html)

<a id="tor-на-whonix"></a>

## Tor на Whonix

1. Сверить два подписанных domain XML с [фрагментами NIC](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-interfaces.xml). У Gateway первый интерфейс `user/passt`, второй — `udp`. Workstation имеет только ответный `udp`. Сохранить порядок интерфейсов. Для проверенного шаблона локальные порты QEMU `5577` и `6688` связываются на `127.0.0.1`. Подтвердить схему конкретного релиза. В XML оставить ноль `portForward`, сетевых management listeners и устройств обмена. [Шлюз XML вверх по течению](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Gateway.xml) · [Рабочая станция XML выше по течению](https://github.com/Kicksecure/libvirt-dist/blob/master/usr/share/libvirt-dist/xml/Whonix-Workstation.xml)
2. Под пользователем Whonix определить домены из подготовленных XML через `virsh -c qemu:///session define`. Сверить `domiflist` и `dumpxml` у обеих VM. До первого boot применить [правила хоста](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-host.nft.in) через `nft -f` отрендеренного файла. Host `OUTPUT` ограничивает исходящие сокеты UID. Пропускаются две точные пары UDP loopback для QEMU и IPv4 TCP через разрешённый uplink. Локальные адреса, IPv6 и прямой DNS блокируются. Сверить владельцев сокетов через `ps` и `ss -nup`/`ss -ntp` и подтвердить попадание проб в нужные счётчики. [бэкенд-пасс](https://libvirt.org/formatdomain.html#userspace-connection-using-passt) · [Руководство passt](https://passt.top/builds/latest/web/passt.1.html)
3. Запустить Gateway, дождаться bootstrap Tor, затем Workstation. Проверить адреса внутренней сети и часы гостей. Убедиться, что подготовленный SOCKS 9153 слушает внутренний адрес Gateway `10.152.152.10`. Зарезервировать порт за тестовой Lab. Адаптер A′ предлагает только SOCKS5 `NO AUTHENTICATION REQUIRED`. Проверить ответ `05 00` от listener и ограничить доступ ACL из следующего шага. [Подготовленные SOCKS-порты](https://www.whonix.org/wiki/Stream_Isolation)
4. В режиме измерения на Gateway объединить [настройки отключения прозрачного TCP/DNS](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-firewall.conf) с поддерживаемым user override выбранного релиза (`/usr/local/etc/whonix_firewall.d/50_user.conf` в актуальной схеме). Перечитать firewall по инструкции релиза. Применить [гостевой ACL](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/whonix-gateway-lab.nft.in) после проверки времени и bootstrap. Повторить проверки после reload. ACL оставляет на внутренней NIC TCP 9153 от `10.152.152.11` и закрывает этот порт на остальных NIC. При смене IP Workstation скорректировать точный ACL до запуска измерения. [Whonix Gateway — брандмауэр](https://www.whonix.org/wiki/Whonix-Gateway_Security_Hardening) · [Отключение прозрачного проксирования](https://www.whonix.org/wiki/Stream_Isolation#Disable_Transparent_Proxying)
5. Для положительного инфраструктурного контроля на Lab выполнить один HTTPS-запрос к своей цели с явным SOCKS5h, проверкой CA и leaf SPKI, без автоперехода по redirect. Использовать клиент с известным происхождением бинарника и подтвердить путь по захвату и журналу цели. Уникальный FQDN должен быть зарегистрирован для опыта заранее.

~~~sh
curl -q --noproxy '' --proxy socks5h://10.152.152.10:9153 \
  --proto '=https' --tlsv1.3 --cacert "$LAB_CA" --pinnedpubkey "$LAB_SPKI" \
  --cert "$LAB_OBSERVE_CERT" --key "$LAB_OBSERVE_KEY" \
  --max-time 25 "https://$LAB_FQDN/probe/$RUN_ID"
~~~

В примере `LAB_SPKI` имеет формат `sha256//BASE64` для curl. Все файлы и имена относятся к пробной цели с синтетической PKI. Если подготовленный клиент запускается через wrapper Whonix, проверить фактический SOCKS конечная точка по трассе процесса.

<a id="нативный-i2p"></a>

## Нативный I2P

1. Создать две Debian VM с локальной консолью и установочным носителем, без временного внешнего интерфейса у Lab. Задать [интерфейсы](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-interfaces.xml) в `devices` собранных доменов. Проверить точные MAC и имена TAP. [Формат доменов libvirt](https://libvirt.org/formatdomain.html)
2. На хосте с выключенными VM отрендерить [внутреннюю сеть](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-internal.xml), [NAT-сеть](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-uplink.xml.in) и [фильтры bridge и inet](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-host.nft.in). Проверить XML и загрузить таблицы стенда. Затем выполнить `virsh -c qemu:///system net-define` для обеих сетей и `net-start` по их именам. Внутренний мост не имеет IP, DHCP, DNS и uplink. NAT принадлежит только WAN NIC Gateway. Проверить адреса мостов, присоединённые TAP и отсутствие IPv6 link-local на лабораторных мостах. На выделенных мостах отключить IPv6 до загрузки гостей. Фильтр bridge отвергает IPv6 с лабораторных портов, а inet закрывает routed IPv6. [Сети libvirt](https://libvirt.org/formatnetwork.html#network-config-with-no-gateway-addresses) · [NAT и фильтрация libvirt](https://libvirt.org/firewall.html)
3. Настроить внутри гостей статический IPv4. Для systemd-networkd использовать файлы [Лаборатория](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-lab.network), [Шлюз LAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-lan.network) и [Шлюз WAN](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2p-gateway-uplink.network). Включить один сетевой менеджер для этих NIC. У Lab оставить только connected route, отключить stub/fallback DNS и проверить фактическую конфигурацию resolver. У Gateway выключить IPv4/IPv6 forwarding и настройку bridge между NIC. Внутренний SAM принимает локальный STREAM TCP.
4. Установить i2pd из проверенных пакетов только в Gateway. Применить [конфигурацию роутера](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-gateway.conf.in) и исключить заводские клиентские/серверные туннели в фактически загружаемых каталогах. Включены IPv4 peer-транспорты NTCP2/SSU2, подписанный локальный reseed, SAM `172.30.50.1:7656` и loopback-консоль. Выключены outproxy, proxy listeners, I2CP, I2PControl и UPnP. Входящий проброс на домашнем маршрутизаторе отсутствует. Проверить фактические listeners, включая SAM UDP, и доступность только SAM TCP с внутренней Lab. На хосте L2 допускает только ARP и точный TCP SAM между назначенными TAP, IPv4 и MAC. Пакеты в хост и другие сети отбрасываются. [Настройки i2pd](https://docs.i2pd.website/en/latest/user-guide/configuration/) · [NTCP2 и SSU2](https://i2p.net/en/docs/overview/transport/)
5. После готовности туннелей запустить Lab. Проверить SAM handshake и отдельный STREAM к зарегистрированному полному Destination подконтрольной цели. На её независимом роутере использовать [серверный TCP-туннель](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-target-tunnel.conf) к `127.0.0.1:8443`. Закрепить целевое TLS-имя, CA и SPKI. Связать ответ с журналом туннеля и TLS-сервиса по `run_id`. `HELLO REPLY RESULT=OK` подтверждает готовность SAM listener. Для пробы оставить открыт управляющий сокет STREAM session. Через отдельный сокет выполнить HELLO и STREAM CONNECT с закреплённым Destination. После положительного результата выполнить TLS поверх этого же потока. [SAM v3](https://i2p.net/en/docs/api/samv3/) · [Серверные туннели i2pd](https://docs.i2pd.website/en/latest/user-guide/tunnels/)
6. Для доставки снимков на независимом целевом роутере подготовить [отдельный TCP-туннель feed](../../../../../handoff/TRANSPORT-LAB-2026-11-12/templates/i2pd-feed-tunnel.conf) к `127.0.0.1:8444`. Его ключ и публичный Destination выделяются отдельно от туннеля Kubernetes. До запуска сверить экспорт Destination, TLS-пины и SnapshotID по [профилю публикации](../../../../../scripts/docker-delivery/profiles/i2p/PUBLICATION.md#сверка-туннеля-и-tls-пинов).

<a id="исходники-снимки-и-экспорт-журналов"></a>

## Исходники, снимки и экспорт журналов

Создать один выключенный базовый снимок каждой пары после проверки сети и до ввода тестовых ключей. Привязать имя снимка к дайджест образа и конфигурации. Для разных пар выпустить отдельные тестовые ключи. Для измерения экспортировать из проверенной ревизии только утверждённые пути через `git archive`, добавив синтетические тестовые данные, checksum и офлайн зависимости. Подключить образ отдельным только для чтения диском. Проверить его состав по allowlist и просмотреть содержимое на рабочие PKI, токены и kubeconfig.

Узкий экспорт из гостя — структурированные текстовые записи через локальную консоль. Pcap и правила хоста сохранять на стороне гипервизора, журналы цели — на независимом узле. Для объёмных гостевых файлов использовать отдельный ограниченный виртуальный диск, отключить его после остановки VM и извлечь файлы в режиме только для чтения через изолированный инструмент. Гостевую ФС считать недоверенной. Отфильтровать управляющие последовательности и секреты, сохранить разрешённые evidence с хешами и временными метками UTC.

<a id="остановка-и-снятие"></a>

## Остановка и снятие

1. Остановить эксперименты, сохранить журналы, снимки конфигураций, checksums и требуемые свидетельства. Закрыть тестовые ingress на независимых целях, отозвать тестовые credentials и сохранить разрешённые evidence отдельно.
2. Выключить Lab, затем Gateway. Проверить `domstate`. Для Whonix удалить определение только двух принадлежащих стенду VM через `virsh -c qemu:///session undefine` с точными именами. Для Debian I2P выполнить эквивалент в `qemu:///system`. Сверить диски и снимок по зафиксированному инвентарю.
3. После выключения обеих I2P VM остановить и удалить определения `aprime-i2p-lab` и `aprime-i2p-uplink` через `net-destroy` и `net-undefine`. Удалить только таблицы стенда `inet aprime_whonix`, `inet aprime_i2p` и `bridge aprime_i2p_link` и их отдельные include. Сверить остальные таблицы с исходным снимком. Гостевой ACL удаляется вместе с лабораторной системой.
4. Удалять только явно записанные в инвентаре диски и снимки стенда после проверки сохранности evidence. Рабочие бэкапы и отдельное хранилище ключей обслуживаются по своему плану.

[Исходный документ](../../../../../handoff/TRANSPORT-LAB-2026-11-12/DEPLOY.md)
