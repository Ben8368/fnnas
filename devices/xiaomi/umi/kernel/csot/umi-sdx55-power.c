// SPDX-License-Identifier: GPL-2.0
/*
 * Power-on sequence for the SDX55M modem of the Xiaomi Mi 10.
 *
 * The stock esoc driver never boots the modem from the state it powered up
 * in. It first warm-resets it through the PON block of the modem's PMIC
 * (PMX55, SPMI slave 8), waits 150 ms, and only then raises AP2MDM_STATUS;
 * after that the PCIe link comes up and the modem is loaded over MHI.
 *
 * This driver does the same as a regulator, used as the vddpe-3v3 supply
 * of the modem's PCIe controller (RC2), so it runs right before the
 * controller brings the link up. Disabling it lowers AP2MDM_STATUS.
 */

#include <linux/bits.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/regmap.h>
#include <linux/regulator/driver.h>
#include <linux/regulator/of_regulator.h>

#define PON_SW_RST_S2_CTL	0x62
#define PON_SW_RST_S2_CTL2	0x63
#define PON_SW_RST_GO		0x64

#define PON_RESET_EN		BIT(7)
#define PON_SW_RST_GO_VAL	0xa5
#define PON_TYPE_WARM_RESET	0x01

#define UMI_MDM_PON_SETTLE_MS	150

struct umi_mdm {
	struct device *dev;
	struct regmap *map;
	u32 base;
	struct gpio_desc *status;
	bool on;
};

/* qpnp_pon_modem_pwr_off(PON_POWER_OFF_WARM_RESET) of the stock kernel */
static int umi_mdm_warm_reset(struct umi_mdm *m)
{
	int ret;

	ret = regmap_write(m->map, m->base + PON_SW_RST_S2_CTL2, 0);
	if (ret)
		return ret;
	/* at least 10 sleep clock cycles */
	usleep_range(500, 600);

	ret = regmap_write(m->map, m->base + PON_SW_RST_S2_CTL,
			   PON_TYPE_WARM_RESET);
	if (ret)
		return ret;

	ret = regmap_write(m->map, m->base + PON_SW_RST_S2_CTL2, PON_RESET_EN);
	if (ret)
		return ret;
	usleep_range(500, 600);

	return regmap_write(m->map, m->base + PON_SW_RST_GO, PON_SW_RST_GO_VAL);
}

static int umi_mdm_enable(struct regulator_dev *rdev)
{
	struct umi_mdm *m = rdev_get_drvdata(rdev);
	int ret;

	gpiod_set_value_cansleep(m->status, 0);

	ret = umi_mdm_warm_reset(m);
	if (ret) {
		dev_err(m->dev, "modem PMIC warm reset failed: %d\n", ret);
		return ret;
	}
	msleep(UMI_MDM_PON_SETTLE_MS);

	gpiod_set_value_cansleep(m->status, 1);
	m->on = true;
	dev_info(m->dev, "modem warm-reset, AP2MDM_STATUS high\n");

	return 0;
}

static int umi_mdm_disable(struct regulator_dev *rdev)
{
	struct umi_mdm *m = rdev_get_drvdata(rdev);

	gpiod_set_value_cansleep(m->status, 0);
	m->on = false;

	return 0;
}

static int umi_mdm_is_enabled(struct regulator_dev *rdev)
{
	struct umi_mdm *m = rdev_get_drvdata(rdev);

	return m->on;
}

static const struct regulator_ops umi_mdm_ops = {
	.enable = umi_mdm_enable,
	.disable = umi_mdm_disable,
	.is_enabled = umi_mdm_is_enabled,
};

static const struct regulator_desc umi_mdm_desc = {
	.name = "sdx55-power",
	.ops = &umi_mdm_ops,
	.type = REGULATOR_VOLTAGE,
	.owner = THIS_MODULE,
};

static int umi_mdm_probe(struct platform_device *pdev)
{
	struct device *dev = &pdev->dev;
	struct regulator_config cfg = {};
	struct regulator_dev *rdev;
	struct umi_mdm *m;
	int ret;

	m = devm_kzalloc(dev, sizeof(*m), GFP_KERNEL);
	if (!m)
		return -ENOMEM;
	m->dev = dev;

	m->map = dev_get_regmap(dev->parent, NULL);
	if (!m->map)
		return dev_err_probe(dev, -ENODEV, "no PMIC regmap\n");

	ret = of_property_read_u32(dev->of_node, "reg", &m->base);
	if (ret)
		return dev_err_probe(dev, ret, "no PON base address\n");

	/* low until the modem has been reset, as the stock driver does */
	m->status = devm_gpiod_get(dev, "ap2mdm-status", GPIOD_OUT_LOW);
	if (IS_ERR(m->status))
		return dev_err_probe(dev, PTR_ERR(m->status),
				     "no AP2MDM_STATUS GPIO\n");

	cfg.dev = dev;
	cfg.of_node = dev->of_node;
	cfg.driver_data = m;
	cfg.init_data = of_get_regulator_init_data(dev, dev->of_node,
						   &umi_mdm_desc);
	if (!cfg.init_data)
		return -ENOMEM;

	rdev = devm_regulator_register(dev, &umi_mdm_desc, &cfg);
	if (IS_ERR(rdev))
		return dev_err_probe(dev, PTR_ERR(rdev),
				     "cannot register the modem supply\n");

	return 0;
}

static const struct of_device_id umi_mdm_of_match[] = {
	{ .compatible = "xiaomi,umi-sdx55-power" },
	{}
};
MODULE_DEVICE_TABLE(of, umi_mdm_of_match);

static struct platform_driver umi_mdm_driver = {
	.probe = umi_mdm_probe,
	.driver = {
		.name = "umi-sdx55-power",
		.of_match_table = umi_mdm_of_match,
	},
};
module_platform_driver(umi_mdm_driver);

MODULE_DESCRIPTION("Xiaomi Mi 10 SDX55M modem power-on sequence");
MODULE_LICENSE("GPL");
