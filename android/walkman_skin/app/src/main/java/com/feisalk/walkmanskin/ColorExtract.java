package com.feisalk.walkmanskin;

import android.graphics.Bitmap;
import android.graphics.Color;

/**
 * Tiny album-art colour analyser — the shell tint, without pulling in AndroidX
 * Palette (which would force a Gradle/AndroidX build). Downscales the cover and
 * picks the most vibrant colour, plus matching cavity/label/text shades.
 */
public class ColorExtract {

    public int shell;   // translucent plastic tint
    public int cavity;  // dark interior behind the shell
    public int label;   // centre label / lighter plastic
    public int text;    // readable on the label

    /** Hi-Fi Silver fallback when there's no art. */
    public static ColorExtract silver() {
        ColorExtract c = new ColorExtract();
        c.shell = 0xFF9AA3AC;
        c.cavity = 0xFF14171A;
        c.label = 0xFFCDD2D7;
        c.text = 0xFF14171A;
        return c;
    }

    public static ColorExtract from(Bitmap src) {
        if (src == null) return silver();
        Bitmap bm = Bitmap.createScaledBitmap(src, 24, 24, true);
        float[] hsv = new float[3];
        float bestScore = -1f;
        int bestVibrant = 0;
        long sr = 0, sg = 0, sb = 0;
        int n = 0;
        for (int y = 0; y < bm.getHeight(); y++) {
            for (int x = 0; x < bm.getWidth(); x++) {
                int p = bm.getPixel(x, y);
                sr += Color.red(p); sg += Color.green(p); sb += Color.blue(p); n++;
                Color.colorToHSV(p, hsv);
                // favour saturated, mid-bright colours
                float score = hsv[1] * (1f - Math.abs(hsv[2] - 0.6f));
                if (score > bestScore) { bestScore = score; bestVibrant = p; }
            }
        }
        int avg = Color.rgb((int) (sr / n), (int) (sg / n), (int) (sb / n));
        int tint = bestScore > 0.08f ? bestVibrant : avg; // washed-out cover -> use average

        ColorExtract c = new ColorExtract();
        c.shell = tint;
        c.cavity = shade(tint, 0.22f);
        c.label = shade(tint, 1.55f);
        c.text = luminance(c.label) > 0.5f ? 0xFF14171A : 0xFFF2F4F6;
        return c;
    }

    /** Multiply brightness (f<1 darker, f>1 lighter), keep hue/sat. */
    static int shade(int color, float f) {
        float[] hsv = new float[3];
        Color.colorToHSV(color, hsv);
        hsv[2] = Math.max(0f, Math.min(1f, hsv[2] * f));
        if (f > 1f) hsv[1] = hsv[1] * 0.6f; // lighten also desaturates a touch
        return Color.HSVToColor(hsv);
    }

    static float luminance(int c) {
        return (0.299f * Color.red(c) + 0.587f * Color.green(c) + 0.114f * Color.blue(c)) / 255f;
    }
}
