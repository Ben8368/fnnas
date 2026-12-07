# SPDX-License-Identifier: GPL-2.0-only
"""Stage the flashless modem only for the Umi modem profile."""
from shutil import copy2


def replace_one(path, before, after):
    text = path.read_text(encoding='utf-8')
    if text.count(before) != 1:
        raise ValueError(f'Review the Umi SDX55M change against {path} before building')
    path.write_text(text.replace(before, after), encoding='utf-8')


if os.environ.get('CSOT_MODEM') == '1':
    regulator = linux / 'drivers/regulator'
    mhi = linux / 'drivers/bus/mhi/host'
    copy2(here / 'umi-sdx55-power.c', regulator)
    copy2(here / 'mhi_sahara_cdev.c', mhi)
    copy2(here / 'umi-sdx55.dtsi', board)
    append(csot, '#include "umi-sdx55.dtsi"')
    replace_one(regulator / 'Kconfig', 'config REGULATOR_USERSPACE_CONSUMER\n', '''config REGULATOR_UMI_SDX55_POWER
	tristate "Xiaomi Mi 10 SDX55M modem power sequence"
	depends on MFD_SPMI_PMIC && GPIOLIB && OF
	help
	  Warm-reset the flashless SDX55M before PCIe link training on Umi.

config REGULATOR_USERSPACE_CONSUMER
''')
    append(regulator / 'Makefile', 'obj-$(CONFIG_REGULATOR_UMI_SDX55_POWER) += umi-sdx55-power.o')
    append(mhi / 'Kconfig', '''config MHI_UMI_SAHARA
	tristate "Xiaomi Mi 10 SDX55M Sahara and EFS channels"
	depends on MHI_BUS
	help
	  Expose the flashless Umi modem's boot and EFS channels to its userspace server.
''')
    append(mhi / 'Makefile', 'obj-$(CONFIG_MHI_UMI_SAHARA) += mhi_sahara_cdev.o')

    pci = mhi / 'pci_generic.c'
    replace_one(pci, '#include <linux/pci.h>\n',
                '#include <linux/pci.h>\n#include <linux/property.h>\n')
    replace_one(pci, 'static const struct mhi_pci_dev_info mhi_qcom_sdx55_info = {', '''/* The QRTR TFTP path can have eight frames in one window. */
static const struct mhi_channel_config mhi_umi_sdx55_channels[] = {
	MHI_CHANNEL_CONFIG_UL_SBL(2, "UMI_SAHARA", 64, 0),
	MHI_CHANNEL_CONFIG_DL_SBL(3, "UMI_SAHARA", 32, 0),
	MHI_CHANNEL_CONFIG_UL(10, "UMI_EFS", 64, 0),
	MHI_CHANNEL_CONFIG_DL(11, "UMI_EFS", 32, 0),
	MHI_CHANNEL_CONFIG_UL(20, "IPCR", 64, 0),
	MHI_CHANNEL_CONFIG_DL(21, "IPCR", 32, 0),
	MHI_CHANNEL_CONFIG_HW_UL(100, "IP_HW0", 128, 4),
	MHI_CHANNEL_CONFIG_HW_DL(101, "IP_HW0", 128, 5),
};

static const struct mhi_controller_config mhi_umi_sdx55_config = {
	.max_channels = 128,
	.timeout_ms = 8000,
	.num_channels = ARRAY_SIZE(mhi_umi_sdx55_channels),
	.ch_cfg = mhi_umi_sdx55_channels,
	.num_events = ARRAY_SIZE(modem_qcom_v1_mhi_events),
	.event_cfg = modem_qcom_v1_mhi_events,
};

static const struct mhi_pci_dev_info mhi_umi_sdx55_info = {
	.name = "umi-sdx55m",
	.fw = "qcom/sdx55m/sbl1.mbn",
	.config = &mhi_umi_sdx55_config,
	.bar_num = MHI_PCI_DEFAULT_BAR_NUM,
	.dma_data_width = 32,
	.mru_default = 32768,
};

static const struct mhi_pci_dev_info mhi_qcom_sdx55_info = {''')
    replace_one(pci, 'static int mhi_pci_probe(struct pci_dev *pdev, const struct pci_device_id *id)', '''static bool mhi_umi_sdx55_ready;
module_param_named(umi_sdx55_ready, mhi_umi_sdx55_ready, bool, 0600);
MODULE_PARM_DESC(umi_sdx55_ready, "Allow the Umi SDX55M to start once its firmware is staged");

static int mhi_pci_probe(struct pci_dev *pdev, const struct pci_device_id *id)''')
    replace_one(pci, '\tdev_info(&pdev->dev, "MHI PCI device found: %s\\n", info->name);', '''	/* The Umi bootloader overlays the root compatible with kona-mtp. The
	 * board-specific RC marker and the exact modem PCI ID select this path.
	 */
	if (info == &mhi_foxconn_sdx55_info) {
		struct pci_host_bridge *host = pci_find_host_bridge(pdev->bus);

		if (host->dev.parent &&
		    device_property_read_bool(host->dev.parent, "xiaomi,flashless-sdx55")) {
			if (!READ_ONCE(mhi_umi_sdx55_ready))
				return -ENODEV;
			info = &mhi_umi_sdx55_info;
		}
	}

	dev_info(&pdev->dev, "MHI PCI device found: %s\\n", info->name);''')
