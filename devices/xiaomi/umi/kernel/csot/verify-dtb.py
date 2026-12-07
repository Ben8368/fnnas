"""Read back the *compiled* CSOT profile, without touching a device."""
import subprocess
import sys

blob, refresh = sys.argv[1:3]
lab = len(sys.argv) == 3 or sys.argv[3] == '1'
rx_profile = sys.argv[4] if len(sys.argv) > 4 else 'off'
touch_profile = sys.argv[5] if len(sys.argv) > 5 else 'off'

audio_profile = sys.argv[6] if len(sys.argv) > 6 else '0'
modem_profile = sys.argv[7] if len(sys.argv) > 7 else '0'


def get(node, prop, kind='s'):
    return subprocess.check_output(['fdtget', '-t', kind, blob, node, prop], text=True).strip()


def node(label):
    if not lab and label == 'tlmm':
        label = 'fnos_live_tlmm'
    return get('/__symbols__', label)


def properties(path):
    return subprocess.check_output(['fdtget', '-p', blob, path], text=True).split()


def phandle(path):
    return get(path, 'phandle', 'u')


def require(condition, context):
    if not condition:
        raise SystemExit('Unexpected compiled CSOT DTB: ' + context)


require(refresh in ('60', '90'), 'refresh selector')
require(touch_profile == 'off' or (touch_profile == 'st-fts' and not lab and refresh == '90'), 'touch selector')
if touch_profile == 'st-fts':
    touch = node('umi_touch')
    bus = touch.rsplit('/', 1)[0]
    boost = node('umi_touch_boost')
    gpio = phandle(node('tlmm'))
    require(bus == '/soc@0/geniqup@ac0000/i2c@a94000'
            and get(bus, 'status') == 'okay', 'ST FTS GENI bus')
    require(get(touch, 'status') == 'okay' and get(touch, 'reg', 'x') == '49'
            and get(touch, 'compatible') == 'xiaomi,umi-st-fts', 'ST FTS binding')
    require(get(touch, 'interrupt-parent', 'u') == gpio
            and get(touch, 'interrupts', 'u') == '39 8'
            and get(touch, 'reset-gpios', 'u') == f'{gpio} 38 1', 'ST FTS GPIOs')
    require(get(touch, 'vdd-supply', 'u') == phandle('/soc@0/rsc@18200000/regulators-1/ldo1')
            and get(touch, 'avdd-supply', 'u') == phandle('/vreg-touch-vddio')
            and get(touch, 'boost-supply', 'u') == phandle(boost), 'ST FTS supplies')
    require(get(boost, 'gpio', 'u') == f"{phandle('/soc@0/spmi@c440000/pmic@2/gpio@c000')} 5 0"
            and get(boost, 'startup-delay-us', 'u') == '4000'
            and 'enable-active-high' in properties(boost), 'ST FTS boost')
else:
    require('umi_touch_boost' not in properties('/__symbols__'), 'ST FTS disabled profile')
require(get('/', 'model') == 'Xiaomi Mi 10 (CSOT)', 'panel variant')
require(modem_profile in ('0', '1'), 'modem selector')
if not lab:
    rc2 = '/soc@0/pcie@1c10000'
    if modem_profile == '1':
        gic = '/soc@0/interrupt-controller@17a00000'
        pmic = '/soc@0/spmi@c440000/qcom,pmxprairie@8'
        power = node('umi_sdx55_power')
        require(get(rc2, 'status') == 'okay' and 'xiaomi,flashless-sdx55' in properties(rc2)
                and get('/soc@0/phy@1c16000', 'status') == 'okay', 'LTE PCIe RC2/PHY')
        smmu = phandle('/soc@0/iommu@15000000')
        require(get(rc2, 'iommu-map', 'u') == f'0 {smmu} 7424 1 256 {smmu} 7425 1',
                'LTE RC2 requester IDs and SMMU stream IDs')
        require(get(rc2, 'msi-parent', 'u') == phandle(gic) and 'msi-controller' in properties(gic)
                and get(gic, 'mbi-ranges', 'u') == '864 32'
                and get(gic, 'mbi-alias', 'x') == '0 17a10000', 'LTE GICv3 MBI')
        require(get(pmic, 'reg', 'u') == '8 0' and power == pmic + '/modem-power@800'
                and get(rc2, 'vddpe-3v3-supply', 'u') == phandle(power)
                and get(power, 'ap2mdm-status-gpios', 'u') == f"{phandle(node('tlmm'))} 56 0",
                'LTE PMX55 and status GPIO')
    else:
        require('umi_sdx55_power' not in properties('/__symbols__'), 'LTE disabled profile')
if not lab:
    bluetooth = '/soc@0/geniqup@9c0000/serial@998000/bluetooth'
    pmu = '/qca6390-pmu'
    require(get(bluetooth, 'compatible') == 'qcom,qca6390-bt', 'Bluetooth remains enabled')
    require(not {'pinctrl-0', 'pinctrl-names', 'enable-gpios', 'swctrl-gpios'} & set(properties(bluetooth)),
            'Bluetooth must not claim the PMU pins')
    require(get(pmu, 'bt-enable-gpios', 'u').split()[-2:] == ['21', '0'], 'PMU must retain BT_EN')
    for name, ldo in zip(('rfacmn', 'aon', 'btcmx', 'rfa0p8', 'rfa1p2', 'rfa1p7'), (0, 1, 4, 5, 6, 7)):
        require(get(bluetooth, f'vdd{name}-supply', 'u') == phandle(f'{pmu}/regulators/ldo{ldo}'),
                f'Bluetooth PMU vdd{name} supply')
    glue = '/soc@0/usb@a6f8800'
    dwc3 = glue + '/usb@a600000'
    pmic = '/soc@0/spmi@c440000/pmic@2'
    typec = pmic + '/typec@1500'
    connector = typec + '/connector'
    vbus = pmic + '/usb-vbus-regulator@1100'
    require(get(glue, 'status') == 'okay' and get(dwc3, 'dr_mode') == 'otg'
            and 'usb-role-switch' in properties(dwc3)
            and get(dwc3, 'role-switch-default-mode') == 'peripheral'
            and get(dwc3, 'maximum-speed') == 'high-speed', 'USB 2.0 dual-role controller')
    require(get(typec, 'status') == 'okay' and get(vbus, 'status') == 'okay'
            and get(typec, 'vdd-vbus-supply', 'u') == phandle(vbus), 'Type-C VBUS supply')
    require(get(connector, 'data-role') == get(connector, 'power-role') == 'dual'
            and {'source-pdos', 'sink-pdos'} <= set(properties(connector)), 'Type-C dual roles')
    usb_endpoint = dwc3 + '/ports/port@0/endpoint'
    typec_endpoint = connector + '/ports/port@0/endpoint'
    require(get(usb_endpoint, 'remote-endpoint', 'u') == phandle(typec_endpoint)
            and get(typec_endpoint, 'remote-endpoint', 'u') == phandle(usb_endpoint),
            'Type-C to DWC3 USB2 endpoint graph')
if lab:
    port = node('pm8150b_typec') + '/connector'
    require(get(port, 'power-role') == 'sink' and get(port, 'data-role') == 'device', 'USB roles')
    require('source-pdos' not in properties(port), 'OTG')
    pdos = [int(v, 16) for v in get(port + '/capabilities/caps-1', 'sink-pdos', 'x').split()]
    require(any(v >> 30 == 0 and (v >> 10 & 1023) == 180 for v in pdos), '9 V fixed PDO')
    require(any(v >> 28 == 12 for v in pdos), 'PPS APDO')
    for label, compatible in [('umi_charger', 'qcom,pm8150b-charger'), ('umi_fg', 'qcom,pm8150b-fg'),
                              ('umi_pps', 'xiaomi,umi-bq25970'), ('umi_nfc', 'nxp,sn100t'),
                              ('umi_csot', 'xiaomi,umi-csot')]:
        require(get(node(label), 'compatible') == compatible, label)
    require(get(node('umi_pps'), 'reg', 'x') == '66' and get(node('umi_nfc'), 'reg', 'x') == '28', 'I2C addresses')
    if rx_profile == 'off':
        require('umi_wireless_rx' not in properties('/__symbols__'), 'wireless RX disabled profile')
    else:
        require(rx_profile in ('observe', 'link', 'epp', 'buck'), 'wireless RX profile selector')
        rx = node('umi_wireless_rx')
        divider = node('umi_divider')
        require(get(rx, 'compatible') == 'xiaomi,umi-rx1619'
                and get(rx, 'reg', 'x') == '61', 'RX1619 node')
        require(get(divider, 'compatible') == 'xiaomi,umi-ln8282'
                and get(divider, 'reg', 'x') == '55', 'LN8282 node')
        require('qcom,wireless-rx' in properties(node('umi_charger')),
                'wireless RX charger reference')
else:
    pon = '/soc@0/spmi@c440000/pmic@0/pon@800'
    require(get(pon, 'compatible') == 'qcom,pm8998-pon'
            and get(pon, 'mode-bootloader', 'u') == '2', 'PM8150 Fastboot reboot mode')
    ramoops = '/reserved-memory/ramoops@b0000000'
    require(get(ramoops, 'compatible') == 'ramoops'
            and get(ramoops, 'console-size', 'x') == '200000', 'ramoops console log')
    pmic = '/soc@0/spmi@c440000/pmic@2'
    charger = pmic + '/charger@1000'
    adc = pmic + '/adc@3100'
    require(get(adc, 'compatible') == 'qcom,spmi-adc5'
            and ('status' not in properties(adc) or get(adc, 'status') == 'okay'),
            'PM8150B ADC5 provider')
    adc_phandle = phandle(adc)
    require(get(charger, 'status') == 'okay'
            and get(charger, 'io-channel-names') == 'usb_in_i_uv usb_in_v_div_16'
            and get(charger, 'io-channels', 'u').split() == [adc_phandle, '7', adc_phandle, '8'],
            'PM8150B charger ADC5 channels')
    require(get('/soc@0/gpu@3d00000/zap-shader', 'firmware-name') == 'qcom/sm8250/a650_zap.mbn',
            'Adreno early ZAP firmware path')
    if touch_profile == 'off':
        require(get('/soc@0/geniqup@ac0000/i2c@a94000', 'status') == 'disabled', 'FTS off')
    adsp = '/soc@0/remoteproc@17300000'
    amps = '/soc@0/geniqup@9c0000/i2c@98c000'
    require(audio_profile == '0' or (audio_profile == '1' and refresh == '90'), 'audio selector')
    audio_status = 'okay' if audio_profile == '1' else 'disabled'
    for path in (adsp, '/sound', '/soc@0/pinctrl@33c0000', '/soc@0/codec@3370000',
                 '/soc@0/rxmacro@3200000', '/soc@0/txmacro@3220000',
                 '/soc@0/soundwire@3210000', '/soc@0/soundwire@3230000',
                 '/audio-codec', f'{amps}/speaker-amp@40', f'{amps}/speaker-amp@42'):
        require(get(path, 'status') == audio_status, path)
    if audio_profile == '1':
        require(get(adsp, 'firmware-name') == 'qcom/sm8250/xiaomi/umi/adsp.mdt', 'Umi ADSP firmware')
        require(get('/soc@0/soundwire@3210000/wcd9380-rx@0,4', 'reg', 'u') == '0 4'
                and get('/soc@0/soundwire@3230000/wcd9380-tx@0,3', 'reg', 'u') == '0 3',
                'Umi WCD9380 SoundWire link and unique IDs')
        top = phandle(f'{amps}/speaker-amp@42')
        bottom = phandle(f'{amps}/speaker-amp@40')
        require(get('/sound/speaker-dai-link/codec', 'sound-dai', 'u') == f'{top} 0 {bottom} 0',
                'Umi amplifier stereo order')
        require(get('/sound/mm2-dai-link/cpu', 'sound-dai', 'u').split()[-1] == '1'
                and get('/sound/wcd-capture-dai-link/cpu', 'sound-dai', 'u').split()[-1] == '120',
                'Umi internal microphone route')
fb = node('framebuffer')
require('status' not in properties(fb) or get(fb, 'status') == 'okay', 'framebuffer hand-off')
require(fb == '/chosen/framebuffer@9c000000' and get(fb, 'compatible') == 'simple-framebuffer', 'ABL framebuffer')
require([get(fb, prop, 'u') for prop in ('width', 'height', 'stride')] == ['1080', '2340', '4320']
        and get(fb, 'format') == 'a8r8g8b8', 'ABL framebuffer layout')
splash = node('cont_splash_mem')
require(get(fb, 'reg', 'x') == get(splash, 'reg', 'x') == '0 9c000000 0 2300000', 'splash reservation')
require('no-map' in properties(splash), 'splash no-map')
require(get('/reserved-memory/dfps-data@9e300000', 'reg', 'x') == '0 9e300000 0 100000', 'DFPS reservation')
panel = node('umi_csot')
mdss, dsi, phy, output = (node(label) for label in
    ('mdss', 'mdss_dsi0' if lab else 'fnos_live_dsi0', 'mdss_dsi0_phy', 'mdss_dsi0_out'))
require(all(get(path, 'status') == 'okay' for path in (mdss, dsi, phy)), 'MDSS/DSI/PHY status')
require(get(mdss, 'resets', 'u').split() == [phandle(node('dispcc')), '0'], 'MDSS core reset')
require('refgen-supply' not in properties(dsi), 'legacy DSI refgen-supply')
require(get(dsi, 'vdda-supply', 'u') == phandle(node('vreg_l9a_1p2')), 'DSI LDO9 supply')
require(get(phy, 'vdds-supply', 'u') == phandle(node('vreg_l5a_0p88')), 'DSI PHY LDO5 supply')
require(panel == dsi + '/panel@0', 'panel on DSI0')
endpoint = node('umi_csot_in')
require(get(output, 'data-lanes', 'u') == '0 1 2 3'
        and get(output, 'remote-endpoint', 'u') == phandle(endpoint)
        and get(endpoint, 'remote-endpoint', 'u') == phandle(output), 'DSI panel graph')
require(get(panel, 'compatible') == 'xiaomi,umi-csot', 'panel compatible')
gpio = phandle(node('tlmm'))
require(get(panel, 'reset-gpios', 'u').split() == [gpio, '12', '1'], 'reset GPIO')
require(('disprate-gpios' in properties(panel)) == (refresh == '90'), 'panel rate-select ownership')
if refresh == '90':
    require(get(panel, 'disprate-gpios', 'u').split() == [gpio, '50', '0'], 'rate GPIO')
reserved = list(map(int, get(node('tlmm'), 'gpio-reserved-ranges', 'u').split()))
require(len(reserved) % 2 == 0, 'GPIO reservation format')
ranges = list(zip(reserved[::2], reserved[1::2]))
require(not any(start <= 12 < start + count for start, count in ranges), 'panel reset GPIO12 is reserved')
require(any(start <= 50 < start + count for start, count in ranges) == (refresh == '60'),
        'GPIO50 reservation for selected refresh rate')
print('PASS: compiled native CSOT display profile (' + refresh + ' Hz, RX ' + rx_profile + ')')
