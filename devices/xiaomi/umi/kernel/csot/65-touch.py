"""Stage the optional Umi ST touchscreen in the native CSOT build."""
from shutil import copy2

if os.environ.get('CSOT_TOUCH') == 'st-fts':
    # Linux 6.18 uses offset zero for generic SM8250. The Umi SE5 client
    # requires the wrap1 offset found by colorgarden and used by Nura.
    gpi = linux / 'drivers/dma/qcom/gpi.c'
    source = gpi.read_text(encoding='utf-8')
    anchor = '\t{ .compatible = "qcom,sm8250-gpi-dma", .data = (void *)0x0 },\n'
    match = '\t{ .compatible = "qcom,sm8250-gpi-dma-1", .data = (void *)0x6000 },\n'
    if match not in source:
        if source.count(anchor) != 1 or '"qcom,sm8250-gpi-dma-1"' in source:
            raise ValueError('Review the SM8250 GPI DMA match table before building ST FTS')
        gpi.write_text(source.replace(anchor, anchor + match), encoding='utf-8')
    drivers = linux / 'drivers/input/touchscreen'
    copy2(here / 'umi-st-fts.c', drivers)
    append(drivers / 'Kconfig', '''
config TOUCHSCREEN_UMI_ST_FTS
	tristate "Xiaomi Mi 10 ST FTS touchscreen"
	depends on INPUT_TOUCHSCREEN && I2C && GPIOLIB && REGULATOR
	depends on ARCH_QCOM || COMPILE_TEST
''')
    append(drivers / 'Makefile', 'obj-$(CONFIG_TOUCHSCREEN_UMI_ST_FTS) += umi-st-fts.o')
    copy2(here / 'umi-st-fts.dtsi', board)
    append(csot, '#include "umi-st-fts.dtsi"')
