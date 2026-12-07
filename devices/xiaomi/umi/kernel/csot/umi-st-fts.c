// SPDX-License-Identifier: GPL-2.0-only
/* Xiaomi Umi ST FTS5 input, using the controller's resident firmware. */
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/i2c.h>
#include <linux/input.h>
#include <linux/input/mt.h>
#include <linux/input/touchscreen.h>
#include <linux/interrupt.h>
#include <linux/module.h>
#include <linux/of.h>
#include <linux/pm.h>
#include <linux/regulator/consumer.h>

#define UMI_FTS_SLOTS 10
#define UMI_FTS_EVENT_SIZE 8
#define UMI_FTS_FIFO_DEPTH 32
#define UMI_FTS_READY 0x03
#define UMI_FTS_ENTER 0x13
#define UMI_FTS_MOVE  0x23
#define UMI_FTS_LEAVE 0x33

struct umi_fts {
	struct i2c_client *client;
	struct gpio_desc *reset;
	struct input_dev *input;
	struct touchscreen_properties properties;
};

static int umi_fts_read(struct i2c_client *client, const u8 *command,
			unsigned int command_len, u8 *data, unsigned int len)
{
	struct i2c_msg messages[] = {
		{ .addr = client->addr, .len = command_len, .buf = (u8 *)command },
		{ .addr = client->addr, .flags = I2C_M_RD, .len = len, .buf = data },
	};
	int ret = i2c_transfer(client->adapter, messages, ARRAY_SIZE(messages));

	return ret == ARRAY_SIZE(messages) ? 0 : (ret < 0 ? ret : -EIO);
}

static int umi_fts_event(struct i2c_client *client, u8 *event)
{
	const u8 command = 0x86;

	return umi_fts_read(client, &command, sizeof(command), event,
			    UMI_FTS_EVENT_SIZE);
}

static int umi_fts_start(struct umi_fts *ts)
{
	const u8 read_id[] = { 0xfa, 0x20, 0, 0, 0 };
	const u8 scan[] = { 0xa0, 0, 1 };
	u8 event[UMI_FTS_EVENT_SIZE], id[2];
	int i, ret;

	gpiod_set_value_cansleep(ts->reset, 1);
	msleep(10);
	gpiod_set_value_cansleep(ts->reset, 0);
	for (i = 0; i < 30; i++) {
		msleep(10);
		ret = umi_fts_event(ts->client, event);
		if (!ret && event[0] == UMI_FTS_READY)
			break;
	}
	if (i == 30)
		return -ETIMEDOUT;

	ret = umi_fts_read(ts->client, read_id, sizeof(read_id), id, sizeof(id));
	if (ret)
		return ret;
	/* FTS521 hardware ID on the CSOT/ST reference board, in wire order. */
	if (id[0] != 0x36 || id[1] != 0x39) {
		dev_err(&ts->client->dev, "unexpected FTS hardware ID %*ph\n",
			(int)sizeof(id), id);
		return -ENODEV;
	}

	ret = i2c_master_send(ts->client, scan, sizeof(scan));
	return ret == sizeof(scan) ? 0 : (ret < 0 ? ret : -EIO);
}

static void umi_fts_release_all(struct input_dev *input)
{
	int slot;

	for (slot = 0; slot < UMI_FTS_SLOTS; slot++) {
		input_mt_slot(input, slot);
		input_mt_report_slot_inactive(input);
	}
}

static irqreturn_t umi_fts_irq(int irq, void *arg)
{
	struct umi_fts *ts = arg;
	u8 event[UMI_FTS_EVENT_SIZE];
	unsigned int slot, x, y;
	int i, ret;

	for (i = 0; i < UMI_FTS_FIFO_DEPTH; i++) {
		ret = umi_fts_event(ts->client, event);
		if (ret) {
			dev_err_ratelimited(&ts->client->dev, "FIFO read failed: %d\n", ret);
			umi_fts_release_all(ts->input);
			/* Avoid spinning on an asserted line while the bus is down. */
			msleep(20);
			break;
		}
		if (!event[0])
			break;
		if (event[0] == UMI_FTS_READY) {
			umi_fts_release_all(ts->input);
			continue;
		}

		slot = event[1] >> 4;
		if (slot >= UMI_FTS_SLOTS)
			continue;
		switch (event[0]) {
		case UMI_FTS_LEAVE:
			input_mt_slot(ts->input, slot);
			input_mt_report_slot_inactive(ts->input);
			break;
		case UMI_FTS_ENTER:
		case UMI_FTS_MOVE:
			x = event[2] | ((event[3] & 0x0f) << 8);
			y = (event[3] >> 4) | (event[4] << 4);
			if (x > ts->properties.max_x || y > ts->properties.max_y)
				break;
			input_mt_slot(ts->input, slot);
			input_mt_report_slot_state(ts->input, MT_TOOL_FINGER, true);
			touchscreen_report_pos(ts->input, &ts->properties, x, y, true);
			break;
		default:
			break;
		}
	}
	input_mt_sync_frame(ts->input);
	input_sync(ts->input);
	return IRQ_HANDLED;
}

static void umi_fts_hold_reset(void *data)
{
	struct umi_fts *ts = data;

	gpiod_set_value_cansleep(ts->reset, 1);
}

static int umi_fts_probe(struct i2c_client *client)
{
	struct device *dev = &client->dev;
	struct umi_fts *ts;
	int ret;

	if (!i2c_check_functionality(client->adapter, I2C_FUNC_I2C) || client->irq <= 0)
		return -ENODEV;
	ts = devm_kzalloc(dev, sizeof(*ts), GFP_KERNEL);
	if (!ts)
		return -ENOMEM;
	ts->client = client;
	i2c_set_clientdata(client, ts);
	ts->reset = devm_gpiod_get(dev, "reset", GPIOD_OUT_HIGH);
	if (IS_ERR(ts->reset))
		return dev_err_probe(dev, PTR_ERR(ts->reset), "failed to get reset GPIO\n");

	ret = devm_regulator_get_enable(dev, "vdd");
	if (ret)
		return dev_err_probe(dev, ret, "failed to enable VDD\n");
	ret = devm_regulator_get_enable(dev, "avdd");
	if (ret)
		return dev_err_probe(dev, ret, "failed to enable AVDD\n");
	ret = devm_regulator_get_enable(dev, "boost");
	if (ret)
		return dev_err_probe(dev, ret, "failed to enable touch boost\n");
	ret = devm_add_action_or_reset(dev, umi_fts_hold_reset, ts);
	if (ret)
		return ret;

	ts->input = devm_input_allocate_device(dev);
	if (!ts->input)
		return -ENOMEM;
	ts->input->name = "Umi ST FTS Touchscreen";
	ts->input->id.bustype = BUS_I2C;
	input_set_abs_params(ts->input, ABS_MT_POSITION_X, 0, 1079, 0, 0);
	input_set_abs_params(ts->input, ABS_MT_POSITION_Y, 0, 2339, 0, 0);
	touchscreen_parse_properties(ts->input, true, &ts->properties);
	ret = input_mt_init_slots(ts->input, UMI_FTS_SLOTS, INPUT_MT_DIRECT);
	if (ret)
		return ret;

	ret = umi_fts_start(ts);
	if (ret)
		return dev_err_probe(dev, ret, "FTS initialization failed\n");
	ret = input_register_device(ts->input);
	if (ret)
		return ret;
	return devm_request_threaded_irq(dev, client->irq, NULL, umi_fts_irq,
					 IRQF_ONESHOT, dev_name(dev), ts);
}

static int umi_fts_suspend(struct device *dev)
{
	struct umi_fts *ts = dev_get_drvdata(dev);

	disable_irq(ts->client->irq);
	umi_fts_hold_reset(ts);
	umi_fts_release_all(ts->input);
	input_mt_sync_frame(ts->input);
	input_sync(ts->input);
	return 0;
}

static int umi_fts_resume(struct device *dev)
{
	struct umi_fts *ts = dev_get_drvdata(dev);
	int ret = umi_fts_start(ts);

	if (ret)
		umi_fts_hold_reset(ts);
	enable_irq(ts->client->irq);
	return ret;
}

static DEFINE_SIMPLE_DEV_PM_OPS(umi_fts_pm, umi_fts_suspend, umi_fts_resume);

static const struct of_device_id umi_fts_of_match[] = {
	{ .compatible = "xiaomi,umi-st-fts" },
	{ }
};
MODULE_DEVICE_TABLE(of, umi_fts_of_match);

static struct i2c_driver umi_fts_driver = {
	.driver = {
		.name = "umi-st-fts",
		.of_match_table = umi_fts_of_match,
		.pm = pm_sleep_ptr(&umi_fts_pm),
	},
	.probe = umi_fts_probe,
};
module_i2c_driver(umi_fts_driver);

MODULE_DESCRIPTION("Xiaomi Mi 10 Umi ST FTS touchscreen");
MODULE_LICENSE("GPL");
