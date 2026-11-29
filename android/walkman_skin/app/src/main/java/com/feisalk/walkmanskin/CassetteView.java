package com.feisalk.walkmanskin;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.view.View;

import java.util.Random;

/**
 * Album-tinted translucent cassette, drawn procedurally to roughly the fidelity
 * of Sony's own cassette asset: bevelled glossy shell, plastic texture, paper
 * label carrying the cover art, recessed reel wells with brown tape packs,
 * cream toothed hubs + 3-spoke spindles, a tape window with tick guides, and
 * metallic screws. Colour from the cover; translucency a per-album seeded roll.
 * Static in M2 (reel angle fixed); M3 spins + winds.
 */
public class CassetteView extends View {

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();

    private ColorExtract col = ColorExtract.silver();
    private Bitmap art;
    private String albumKey = "";
    private String title = "", artist = "";
    private float progress = 0f;
    private float shellAlpha = 0.80f;
    float reelAngle = 0f; // M3 will drive this

    private static final int CREAM = 0xFFE9E2CE;
    private static final int TAPE = 0xFF3A2A1E;
    private static final int TAPE_HI = 0xFF5C4631;

    public CassetteView(Context c) {
        super(c);
        setLayerType(LAYER_TYPE_SOFTWARE, null); // for shadow layers
    }

    public void update(Bitmap art, String title, String artist, String albumKey, float progress) {
        this.art = art;
        this.title = title == null ? "" : title;
        this.artist = artist == null ? "" : artist;
        this.progress = Math.max(0f, Math.min(1f, progress));
        if (!albumKey.equals(this.albumKey)) {
            this.albumKey = albumKey;
            this.col = ColorExtract.from(art);
            float roll = new Random(albumKey.hashCode()).nextFloat();
            this.shellAlpha = 0.66f + roll * (0.90f - 0.66f);
        }
        invalidate();
    }

    @Override
    protected void onDraw(Canvas cv) {
        int W = getWidth(), H = getHeight();
        cv.drawColor(0xFF121417);

        float cw = W * 0.92f;
        float ch = cw / 1.6f;
        if (ch > H * 0.62f) { ch = H * 0.62f; cw = ch * 1.6f; }
        float left = (W - cw) / 2f, top = (H - ch) / 2f;
        r.set(left, top, left + cw, top + ch);
        float rad = ch * 0.06f;

        // --- drop shadow ---
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFF000000);
        p.setShadowLayer(ch * 0.06f, 0, ch * 0.03f, 0xDD000000);
        cv.drawRoundRect(r, rad, rad, p);
        p.clearShadowLayer();

        // --- shell body: vertical tint gradient over dark bg => tinted plastic ---
        int shellTop = withAlpha(ColorExtract.shade(col.shell, 1.25f), shellAlpha);
        int shellBot = withAlpha(ColorExtract.shade(col.shell, 0.70f), Math.min(1f, shellAlpha + 0.08f));
        p.setShader(new LinearGradient(0, r.top, 0, r.bottom, shellTop, shellBot, Shader.TileMode.CLAMP));
        cv.drawRoundRect(r, rad, rad, p);
        p.setShader(null);

        // plastic texture: faint fine hatch, clipped to shell
        int save = cv.save();
        Path shellClip = new Path();
        shellClip.addRoundRect(r, rad, rad, Path.Direction.CW);
        cv.clipPath(shellClip);
        p.setColor(0x10000000);
        p.setStrokeWidth(1f);
        for (float y = r.top; y < r.bottom; y += 4f) cv.drawLine(r.left, y, r.right, y, p);
        // diagonal gloss sheen
        p.setShader(new LinearGradient(r.left, r.top, r.left + cw * 0.6f, r.top + ch * 0.9f,
                new int[]{0x33FFFFFF, 0x00FFFFFF, 0x0CFFFFFF}, new float[]{0f, 0.45f, 1f}, Shader.TileMode.CLAMP));
        cv.drawRect(r, p);
        p.setShader(null);
        cv.restoreToCount(save);

        // inner bevel
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, ch * 0.012f));
        p.setColor(0x33FFFFFF);
        RectF inner = new RectF(r); inner.inset(ch * 0.015f, ch * 0.015f);
        cv.drawRoundRect(inner, rad * 0.8f, rad * 0.8f, p);
        p.setColor(0x33000000);
        RectF outer = new RectF(r); outer.inset(-1, -1);
        cv.drawRoundRect(outer, rad, rad, p);
        p.setStyle(Paint.Style.FILL);

        // --- paper label carrying the album art ---
        float border = ch * 0.085f;
        RectF label = new RectF(r.left + border, r.top + border * 0.8f, r.right - border, r.bottom - border);
        float lrad = rad * 0.6f;
        p.setColor(withAlpha(col.label, 0.97f));
        cv.drawRoundRect(label, lrad, lrad, p);
        if (art != null) {
            save = cv.save();
            Path lc = new Path();
            lc.addRoundRect(label, lrad, lrad, Path.Direction.CW);
            cv.clipPath(lc);
            Matrix m = new Matrix();
            float s = Math.max(label.width() / art.getWidth(), label.height() / art.getHeight());
            m.setScale(s, s);
            m.postTranslate(label.centerX() - art.getWidth() * s / 2f,
                    label.centerY() - art.getHeight() * s / 2f);
            BitmapShader bs = new BitmapShader(art, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP);
            bs.setLocalMatrix(m);
            p.setShader(bs);
            cv.drawRect(label, p);
            p.setShader(null);
            // tinted band at bottom of label for text legibility
            p.setShader(new LinearGradient(0, label.bottom - ch * 0.26f, 0, label.bottom,
                    0x00000000, 0xCC000000, Shader.TileMode.CLAMP));
            cv.drawRect(label.left, label.bottom - ch * 0.26f, label.right, label.bottom, p);
            p.setShader(null);
            cv.restoreToCount(save);
        }

        // geometry for reels
        float cx = r.centerX();
        float reelY = r.top + ch * 0.46f;
        float reelDX = cw * 0.23f;
        float lx = cx - reelDX, rx = cx + reelDX;
        float wellR = ch * 0.21f;
        float hubR = ch * 0.052f;
        float packMin = hubR * 1.45f, packMax = ch * 0.185f;
        float packL = lerp(packMin, packMax, 1f - progress);
        float packR = lerp(packMin, packMax, progress);

        // tape window between reels (recessed, with tick guides)
        drawTapeWindow(cv, cx, reelY, wellR, ch);

        // reels
        drawReel(cv, lx, reelY, wellR, packL, hubR);
        drawReel(cv, rx, reelY, wellR, packR, hubR);

        // screws
        float sx = ch * 0.055f;
        drawScrew(cv, r.left + sx * 1.2f, r.top + sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.right - sx * 1.2f, r.top + sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.left + sx * 1.2f, r.bottom - sx * 1.0f, sx * 0.5f);
        drawScrew(cv, r.right - sx * 1.2f, r.bottom - sx * 1.0f, sx * 0.5f);

        // title / artist on the label band
        p.setColor(0xFFFFFFFF);
        p.setTextAlign(Paint.Align.CENTER);
        p.setFakeBoldText(true);
        p.setTextSize(ch * 0.085f);
        cv.drawText(ellip(title, 26), cx, label.bottom - ch * 0.10f, p);
        p.setFakeBoldText(false);
        p.setColor(0xCCFFFFFF);
        p.setTextSize(ch * 0.068f);
        cv.drawText(ellip(artist, 30), cx, label.bottom - ch * 0.03f, p);
    }

    private void drawReel(Canvas cv, float x, float y, float wellR, float packR, float hubR) {
        // recessed well with inner shadow
        p.setShader(new RadialGradient(x, y, wellR, 0xFF0C0E10, 0xFF26211C, Shader.TileMode.CLAMP));
        cv.drawCircle(x, y, wellR, p);
        p.setShader(null);

        // tape pack: brown with concentric gloss
        p.setColor(TAPE);
        cv.drawCircle(x, y, packR, p);
        p.setStyle(Paint.Style.STROKE);
        p.setColor(TAPE_HI);
        for (float rr = hubR * 1.5f; rr < packR; rr += Math.max(3f, packR * 0.12f)) {
            p.setStrokeWidth(1.5f);
            cv.drawCircle(x, y, rr, p);
        }
        // a soft highlight arc on the pack (top-left light)
        p.setStrokeWidth(packR * 0.5f);
        p.setColor(0x22FFFFFF);
        cv.drawArc(new RectF(x - packR * 0.7f, y - packR * 0.7f, x + packR * 0.7f, y + packR * 0.7f),
                200, 80, false, p);
        p.setStyle(Paint.Style.FILL);

        // cream toothed sprocket ring
        float ringR = hubR * 1.5f;
        p.setColor(CREAM);
        cv.drawCircle(x, y, ringR, p);
        p.setColor(0xFFBDB49A);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(ringR * 0.22f);
        int teeth = 24;
        for (int i = 0; i < teeth; i++) {
            double a = Math.PI * 2 * i / teeth + reelAngle;
            float r1 = ringR * 0.86f, r2 = ringR * 1.0f;
            cv.drawLine(x + (float) Math.cos(a) * r1, y + (float) Math.sin(a) * r1,
                    x + (float) Math.cos(a) * r2, y + (float) Math.sin(a) * r2, p);
        }
        p.setStyle(Paint.Style.FILL);

        // black clutch + 3-spoke spindle
        p.setColor(0xFF17140F);
        cv.drawCircle(x, y, hubR, p);
        p.setColor(0xFFD8D2C4);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2.5f, hubR * 0.22f));
        for (int i = 0; i < 3; i++) {
            double a = Math.PI * 2 * i / 3 + reelAngle;
            cv.drawLine(x, y, x + (float) Math.cos(a) * hubR * 0.9f, y + (float) Math.sin(a) * hubR * 0.9f, p);
        }
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFF2A251D);
        cv.drawCircle(x, y, hubR * 0.26f, p);
    }

    private void drawTapeWindow(Canvas cv, float cx, float cy, float wellR, float ch) {
        RectF w = new RectF(cx - wellR * 0.62f, cy - wellR * 0.95f, cx + wellR * 0.62f, cy + wellR * 0.95f);
        float wr = ch * 0.02f;
        p.setColor(0xDD14100C);
        cv.drawRoundRect(w, wr, wr, p);
        // horizontal tape bands
        p.setColor(0x443A2A1E);
        p.setStrokeWidth(Math.max(2f, ch * 0.01f));
        p.setStyle(Paint.Style.STROKE);
        for (float y = w.top + 6; y < w.bottom; y += ch * 0.03f) cv.drawLine(w.left, y, w.right, y, p);
        // vertical guide + ticks
        p.setColor(0x88CFC6AE);
        p.setStrokeWidth(Math.max(1.5f, ch * 0.006f));
        cv.drawLine(cx, w.top + 4, cx, w.bottom - 4, p);
        for (float y = w.top + ch * 0.03f; y < w.bottom; y += ch * 0.045f)
            cv.drawLine(cx - wellR * 0.14f, y, cx + wellR * 0.14f, y, p);
        p.setStyle(Paint.Style.FILL);
    }

    private void drawScrew(Canvas cv, float x, float y, float rr) {
        p.setShader(new RadialGradient(x - rr * 0.3f, y - rr * 0.3f, rr * 1.4f,
                0xFFE8ECEF, 0xFF6C7278, Shader.TileMode.CLAMP));
        cv.drawCircle(x, y, rr, p);
        p.setShader(null);
        p.setColor(0x55000000);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(1.5f, rr * 0.18f));
        cv.drawLine(x - rr * 0.6f, y, x + rr * 0.6f, y, p);
        cv.drawLine(x, y - rr * 0.6f, x, y + rr * 0.6f, p);
        p.setStyle(Paint.Style.FILL);
    }

    static int withAlpha(int color, float a) {
        return (Math.round(Math.max(0f, Math.min(1f, a)) * 255) << 24) | (color & 0x00FFFFFF);
    }

    static float lerp(float a, float b, float t) { return a + (b - a) * t; }

    static String ellip(String s, int n) {
        return s.length() <= n ? s : s.substring(0, n - 1) + "…";
    }
}
