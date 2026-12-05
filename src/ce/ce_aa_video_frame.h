#ifndef I30_CE_AA_VIDEO_FRAME_H
#define I30_CE_AA_VIDEO_FRAME_H

enum { I30_VIDEO_WIDTH = 800, I30_VIDEO_HEIGHT = 480 };

typedef struct I30VideoGeometry {
    unsigned coded_w, coded_h, left, top, width, height;
} I30VideoGeometry;

#endif
