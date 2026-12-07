// SPDX-License-Identifier: LGPL-2.1-or-later
#define _GNU_SOURCE
#include <dlfcn.h>
#include <limits.h>
#include <pthread.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <libavcodec/avcodec.h>
#include <libavutil/opt.h>

#define FNAS_CODEC_VERSION AV_VERSION_INT(62, 28, 101)
#define MAX_HEADER 4096

static struct {
    unsigned (*version)(void);
    const AVCodec *(*find_encoder_by_name)(const char *);
    AVCodecContext *(*alloc_context)(const AVCodec *);
    const AVCodec *(*find_decoder_by_name)(const char *);
    int (*is_encoder)(const AVCodec *);
    int (*is_decoder)(const AVCodec *);
    void (*free_opts)(void *);
    void (*free_mem)(void *);
    int (*set_opt)(void *, const char *, const char *, int);
    int (*open)(AVCodecContext *, const AVCodec *, AVDictionary **);
    int (*receive)(AVCodecContext *, AVPacket *);
    void (*free_context)(AVCodecContext **);
    int (*new_packet)(AVPacket *, int);
    void (*unref)(AVPacket *);
    int (*copy_props)(AVPacket *, const AVPacket *);
    void (*move_ref)(AVPacket *, AVPacket *);
    int supported;
} libav;

struct venus_stream {
    struct venus_stream *next;
    const AVCodecContext *codec;
    int size;
    int first_frame;
    uint8_t header[];
};

static pthread_once_t once = PTHREAD_ONCE_INIT;
static pthread_mutex_t streams_lock = PTHREAD_MUTEX_INITIALIZER;
static struct venus_stream *streams;

static void load_libav(void)
{
    libav.find_encoder_by_name = dlsym(RTLD_NEXT, "avcodec_find_encoder_by_name");
    libav.alloc_context = dlsym(RTLD_NEXT, "avcodec_alloc_context3");
    libav.find_decoder_by_name = dlsym(RTLD_NEXT, "avcodec_find_decoder_by_name");
    libav.is_encoder = dlsym(RTLD_NEXT, "av_codec_is_encoder");
    libav.is_decoder = dlsym(RTLD_NEXT, "av_codec_is_decoder");
    libav.free_opts = dlsym(RTLD_NEXT, "av_opt_free");
    libav.free_mem = dlsym(RTLD_NEXT, "av_free");
    libav.set_opt = dlsym(RTLD_NEXT, "av_opt_set");
    libav.open = dlsym(RTLD_NEXT, "avcodec_open2");
    libav.receive = dlsym(RTLD_NEXT, "avcodec_receive_packet");
    libav.free_context = dlsym(RTLD_NEXT, "avcodec_free_context");
    libav.version = dlsym(RTLD_NEXT, "avcodec_version");
    if (!libav.version || libav.version() != FNAS_CODEC_VERSION)
        return;
    libav.new_packet = dlsym(RTLD_NEXT, "av_new_packet");
    libav.unref = dlsym(RTLD_NEXT, "av_packet_unref");
    libav.copy_props = dlsym(RTLD_NEXT, "av_packet_copy_props");
    libav.move_ref = dlsym(RTLD_NEXT, "av_packet_move_ref");
    libav.supported = libav.receive && libav.free_context && libav.new_packet &&
                      libav.unref && libav.copy_props && libav.move_ref;
}

static int h264_parameter_sets(const AVPacket *packet)
{
    uint32_t state = UINT32_MAX;
    int sps = 0;
    int pps = 0;

    if (packet->size < 4 || packet->size > MAX_HEADER || packet->data[0] || packet->data[1] ||
        (packet->data[2] != 1 && (packet->data[2] || packet->data[3] != 1)))
        return 0;
    for (int i = 0; i < packet->size; i++) {
        state = (state << 8) | packet->data[i];
        if ((state & 0xffffff) != 1)
            continue;
        if (++i == packet->size || (packet->data[i] & 0x80))
            return 0;
        switch (packet->data[i] & 0x1f) {
        case 7:
            sps = 1;
            break;
        case 8:
            pps = 1;
            break;
        default:
            return 0;
        }
        state = UINT32_MAX;
    }
    return sps && pps;
}

static struct venus_stream **find_stream(const AVCodecContext *codec)
{
    struct venus_stream **entry = &streams;

    while (*entry && (*entry)->codec != codec)
        entry = &(*entry)->next;
    return entry;
}

static void forget_stream(const AVCodecContext *codec)
{
    pthread_mutex_lock(&streams_lock);
    struct venus_stream **entry = find_stream(codec);
    if (*entry) {
        struct venus_stream *stream = *entry;
        *entry = stream->next;
        free(stream);
    }
    pthread_mutex_unlock(&streams_lock);
}

static int process_packet(const AVCodecContext *codec, AVPacket *packet, int *retry)
{
    struct venus_stream **entry = find_stream(codec);
    struct venus_stream *stream = *entry;

    if (h264_parameter_sets(packet)) {
        struct venus_stream *replacement = malloc(sizeof(*replacement) + packet->size);
        if (!replacement)
            return AVERROR(ENOMEM);
        replacement->next = stream ? stream->next : NULL;
        replacement->codec = codec;
        replacement->size = packet->size;
        replacement->first_frame = 1;
        memcpy(replacement->header, packet->data, packet->size);
        *entry = replacement;
        free(stream);
        libav.unref(packet);
        *retry = 1;
        return 0;
    }
    if (!stream || !(stream->first_frame || (packet->flags & AV_PKT_FLAG_KEY)))
        return 0;

    AVPacket combined = { 0 };
    if (packet->size > INT_MAX - stream->size)
        return AVERROR(ERANGE);
    int ret = libav.new_packet(&combined, stream->size + packet->size);
    if (ret < 0)
        return ret;
    memcpy(combined.data, stream->header, stream->size);
    memcpy(combined.data + stream->size, packet->data, packet->size);
    ret = libav.copy_props(&combined, packet);
    if (ret < 0) {
        libav.unref(&combined);
        return ret;
    }
    libav.unref(packet);
    libav.move_ref(packet, &combined);
    if (stream->first_frame)
        fputs("umi-media-venus: H.264 parameter sets applied\n", stderr);
    stream->first_frame = 0;
    return 0;
}

int avcodec_receive_packet(AVCodecContext *codec, AVPacket *packet)
{
    pthread_once(&once, load_libav);
    if (!libav.receive)
        return AVERROR(ENOSYS);
    if (!libav.supported || !codec || !codec->codec || strcmp(codec->codec->name, "h264_v4l2m2m"))
        return libav.receive(codec, packet);

    for (;;) {
        int ret = libav.receive(codec, packet);
        if (ret < 0) {
            if (ret == AVERROR_EOF)
                forget_stream(codec);
            return ret;
        }
        int retry = 0;
        pthread_mutex_lock(&streams_lock);
        ret = process_packet(codec, packet, &retry);
        pthread_mutex_unlock(&streams_lock);
        if (ret < 0)
            libav.unref(packet);
        if (!retry)
            return ret;
    }
}

void avcodec_free_context(AVCodecContext **codec)
{
    pthread_once(&once, load_libav);
    if (libav.supported && codec && *codec)
        forget_stream(*codec);
    if (libav.free_context)
        libav.free_context(codec);
}

static int rockchip_h264(const AVCodec *codec)
{
    return codec && libav.is_encoder && libav.is_encoder(codec) &&
           !strcmp(codec->name, "h264_rkmpp");
}

static const AVCodec *software_h264(void)
{
    return libav.supported && libav.find_encoder_by_name ?
           libav.find_encoder_by_name("libx264") : NULL;
}

AVCodecContext *avcodec_alloc_context3(const AVCodec *codec)
{
    pthread_once(&once, load_libav);
    if (!libav.alloc_context)
        return NULL;
    if (libav.supported && libav.set_opt && rockchip_h264(codec)) {
        const AVCodec *fallback = software_h264();
        if (fallback)
            codec = fallback;
    }
    return libav.alloc_context(codec);
}

static void replace_codec_defaults(AVCodecContext *ctx, const AVCodec *original,
                                   AVCodecContext *defaults)
{
    if (ctx->priv_data && original->priv_class)
        libav.free_opts(ctx->priv_data);
    libav.free_mem(ctx->priv_data);
    ctx->priv_data = defaults->priv_data;
    defaults->priv_data = NULL;
    ctx->codec = defaults->codec;
}

static const AVCodec *fallback_square_encoder(AVCodecContext *ctx, const AVCodec *requested)
{
    /* On Umi, the pilot produced 896x864 for this request, then the web player retried segments. */
    if (!requested || strcmp(requested->name, "h264_v4l2m2m") ||
        !libav.is_encoder || !libav.is_encoder(requested) || ctx->codec != requested ||
        ctx->width != 848 || ctx->height != 848 || ctx->pix_fmt != AV_PIX_FMT_NV12 ||
        ctx->internal || ctx->hw_frames_ctx || !libav.alloc_context || !libav.set_opt ||
        !libav.free_opts || !libav.free_mem)
        return NULL;

    const AVCodec *software = software_h264();
    AVCodecContext *defaults = software ? libav.alloc_context(software) : NULL;
    if (!defaults)
        return NULL;
    if (!defaults->priv_data ||
        libav.set_opt(defaults->priv_data, "preset", "ultrafast", 0) < 0 ||
        libav.set_opt(defaults->priv_data, "tune", "zerolatency", 0) < 0 ||
        libav.set_opt(defaults->priv_data, "x264-params",
                      "repeat-headers=1:qpmin=0:qpmax=69:qpstep=4:qcomp=0.6:ipratio=1.4:pbratio=1.3:merange=16", 0) < 0) {
        libav.free_context(&defaults);
        return NULL;
    }

    replace_codec_defaults(ctx, requested, defaults);
    /* The hardware context can contain quantizer defaults that x264 rejects. */
    ctx->qmin = defaults->qmin;
    ctx->qmax = defaults->qmax;
    ctx->qcompress = defaults->qcompress;
    ctx->max_qdiff = defaults->max_qdiff;
    ctx->i_quant_factor = defaults->i_quant_factor;
    ctx->b_quant_factor = defaults->b_quant_factor;
    ctx->me_range = defaults->me_range;
    ctx->max_b_frames = 0;
    libav.free_context(&defaults);
    fputs("umi-media-venus: software H.264 encode for 848x848 output\n", stderr);
    return software;
}

static const AVCodec *fallback_decoder(AVCodecContext *ctx, const AVCodec *requested)
{
    if (!libav.supported || !requested || strcmp(requested->name, "h264_v4l2m2m") ||
        !libav.is_decoder || !libav.is_decoder(requested) || !libav.find_decoder_by_name ||
        !libav.alloc_context || !libav.free_opts || !libav.free_mem || ctx->internal ||
        (ctx->codec && ctx->codec != requested) || (!ctx->codec && ctx->priv_data) ||
        ctx->hw_frames_ctx ||
        (ctx->pix_fmt != AV_PIX_FMT_YUV420P10LE && ctx->pix_fmt != AV_PIX_FMT_YUV420P10BE))
        return NULL;

    /* Venus returns zero frames for High 10 even though avcodec_open2 succeeds. */
    const AVCodec *software = libav.find_decoder_by_name("h264");
    AVCodecContext *defaults = software ? libav.alloc_context(software) : NULL;
    if (!defaults)
        return NULL;

    /* Keep the application-populated public context and replace only codec defaults. */
    replace_codec_defaults(ctx, requested, defaults);
    libav.free_context(&defaults);
    fputs("umi-media-venus: software H.264 decode for 10-bit input\n", stderr);
    return software;
}

int avcodec_open2(AVCodecContext *ctx, const AVCodec *codec, AVDictionary **options)
{
    pthread_once(&once, load_libav);
    if (!libav.open)
        return AVERROR(ENOSYS);
    if (!libav.supported || !ctx)
        return libav.open(ctx, codec, options);

    const AVCodec *requested = codec ? codec : ctx->codec;
    if (rockchip_h264(requested)) {
        /* mediasrv sends a single frame for its placeholder TS. */
        const AVCodec *fallback = software_h264();
        if (fallback && ctx->codec == fallback && ctx->priv_data && libav.set_opt) {
            int ret = libav.set_opt(ctx->priv_data, "preset", "ultrafast", 0);
            if (ret < 0)
                return ret;
            ret = libav.set_opt(ctx->priv_data, "tune", "zerolatency", 0);
            if (ret < 0)
                return ret;
            fputs("umi-media-venus: software H.264 encode for Rockchip placeholder\n", stderr);
            codec = fallback;
        }
    } else {
        const AVCodec *software = fallback_square_encoder(ctx, requested);
        if (!software)
            software = fallback_decoder(ctx, requested);
        if (software)
            codec = software;
    }
    return libav.open(ctx, codec, options);
}
