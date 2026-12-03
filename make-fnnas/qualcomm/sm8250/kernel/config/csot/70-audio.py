# SPDX-License-Identifier: GPL-2.0-only
"""Adapt the stock Umi audio paths without changing other SM8250 cards."""
from shutil import copy2


def replace_one(path, before, after):
    text = path.read_text(encoding='utf-8')
    if text.count(before) != 1:
        raise ValueError(f'Review the Umi audio change against {path} before building')
    path.write_text(text.replace(before, after), encoding='utf-8')


if os.environ.get('CSOT_AUDIO') == '1':
    machine = linux / 'sound/soc/qcom/sm8250.c'
    replace_one(machine, '#include <linux/module.h>\n',
                '#include <linux/module.h>\n#include <linux/of.h>\n')
    replace_one(machine, 'static int sm8250_snd_startup(', '''/* Umi uses two mono amplifiers on a common two-slot I2S bus. */
static int sm8250_umi_speaker_startup(struct snd_soc_pcm_runtime *rtd,
				      unsigned int fmt)
{
	struct snd_soc_dai *codec;
	int i, ret;

	if (rtd->dai_link->num_codecs != 2)
		return -EINVAL;

	for_each_rtd_codec_dais(rtd, i, codec) {
		unsigned int rx[] = { i, i };

		if (!of_device_is_compatible(codec->dev->of_node, "xiaomi,umi-cs35l41"))
			return -EINVAL;
		ret = snd_soc_dai_set_fmt(codec, fmt);
		if (ret)
			return ret;
		ret = snd_soc_component_set_sysclk(codec->component, 0, 0,
						   MI2S_BCLK_RATE, SND_SOC_CLOCK_IN);
		if (ret)
			return ret;
		ret = snd_soc_dai_set_sysclk(codec, 0, MI2S_BCLK_RATE, SND_SOC_CLOCK_IN);
		if (ret)
			return ret;
		ret = snd_soc_dai_set_channel_map(codec, 0, NULL, ARRAY_SIZE(rx), rx);
		if (ret)
			return ret;
	}

	return 0;
}

static int sm8250_snd_startup(''')
    replace_one(machine, '''			Q6AFE_LPASS_CLK_ID_TER_MI2S_IBIT,
			MI2S_BCLK_RATE, SNDRV_PCM_STREAM_PLAYBACK);
		snd_soc_dai_set_fmt(cpu_dai, fmt);
		snd_soc_dai_set_fmt(codec_dai, codec_dai_fmt);
		break;''', '''			Q6AFE_LPASS_CLK_ID_TER_MI2S_IBIT,
			MI2S_BCLK_RATE, SNDRV_PCM_STREAM_PLAYBACK);
		snd_soc_dai_set_fmt(cpu_dai, fmt);
		if (of_device_is_compatible(rtd->card->dev->of_node, "xiaomi,umi-sndcard"))
			return sm8250_umi_speaker_startup(rtd, codec_dai_fmt);
		snd_soc_dai_set_fmt(codec_dai, codec_dai_fmt);
		break;''')
    codec = linux / 'sound/soc/codecs/cs35l41-lib.c'
    replace_one(codec, '#include <linux/module.h>\n',
                '#include <linux/module.h>\n#include <linux/of.h>\n')
    replace_one(codec, '''		if (ret)
			dev_err(dev, "Enable(%d) failed: %d\\n", enable, ret);

		/* Clear PUP/PDN status */
		regmap_write(regmap, CS35L41_IRQ1_STATUS1, pup_pdn_mask);
		break;
	case CS35L41_EXT_BOOST:''', '''		/* Umi's internal-boost amps may omit the completion IRQ. Never
		 * mask an I/O error, and require a hardware readback of the switch.
		 */
		if (ret == -ETIMEDOUT && of_device_is_compatible(dev->of_node, "xiaomi,umi-cs35l41")) {
			ret = regmap_read_bypassed(regmap, CS35L41_PWR_CTRL1, &pwr_ctl1_val);
			if (ret == 0 && !!(pwr_ctl1_val & CS35L41_GLOBAL_EN_MASK) != !!enable)
				ret = -ETIMEDOUT;
			if (!ret)
				dev_warn_ratelimited(dev, "Enable(%d): no completion IRQ, switch verified\\n", enable);
		}
		if (ret)
			dev_err(dev, "Enable(%d) failed: %d\\n", enable, ret);

		/* Clear PUP/PDN status */
		regmap_write(regmap, CS35L41_IRQ1_STATUS1, pup_pdn_mask);
		break;
	case CS35L41_EXT_BOOST:''')
    copy2(here / 'umi-audio.dtsi', board)
    append(csot, '#include "umi-audio.dtsi"')
