package com.feisalk.walkmanskin;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.Canvas;
import android.graphics.Color;
import android.graphics.LinearGradient;
import android.graphics.Matrix;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Shader;
import android.view.View;

import java.util.Random;

/**
 * M2: draws a translucent, album-tinted cassette. Colour comes from the cover
 * (ColorExtract); shell translucency is a per-album random roll, SEEDED from the
 * album identity so a given album always looks the same. Reel tape-packs sit at
 * the real playback progress (static snapshot in M2; M3 adds spin + motion).
 */
public class CassetteView extends View {

    private final Paint p = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final RectF r = new RectF();

    private ColorExtract col = ColorExtract.silver();
    private Bitmap art;
    private String albumKey = "";
    private String title = "", artist = "";
    private float progress = 0f;      // 0..1
    private float shellAlpha = 0.78f; // rolled per album

    public CassetteView(Context c) { super(c); }

    /** Feed one now-playing update from the Sony session. */
    public void update(Bitmap art, String title, String artist, String albumKey, float progress) {
        this.art = art;
        this.title = title == null ? "" : title;
        this.artist = artist == null ? "" : artist;
        this.progress = Math.max(0f, Math.min(1f, progress));
        if (!albumKey.equals(this.albumKey)) {
            this.albumKey = albumKey;
            this.col = ColorExtract.from(art);
            // random translucency per album, stable: seed from album identity
            float roll = new Random(albumKey.hashCode()).nextFloat();
            this.shellAlpha = 0.62f + roll * (0.88f - 0.62f);
        }
        invalidate();
    }

    @Override
    protected void onDraw(Canvas cv) {
        int W = getWidth(), H = getHeight();
        cv.drawColor(0xFF15181B);

        // cassette rect, 100:62, centred with margin
        float margin = W * 0.06f;
        float cw = W - margin * 2f;
        float ch = cw * 0.62f;
        if (ch > H * 0.6f) { ch = H * 0.6f; cw = ch / 0.62f; }
        float left = (W - cw) / 2f, top = (H - ch) / 2f;
        r.set(left, top, left + cw, top + ch);
        float rad = ch * 0.07f;

        // 1) translucent shell over the dark bg => reads as tinted plastic
        p.setStyle(Paint.Style.FILL);
        p.setShader(null);
        p.setColor(withAlpha(col.shell, shellAlpha));
        cv.drawRoundRect(r, rad, rad, p);

        // 2) top highlight (gloss)
        p.setShader(new LinearGradient(0, r.top, 0, r.top + ch * 0.5f,
                0x33FFFFFF, 0x00FFFFFF, Shader.TileMode.CLAMP));
        cv.drawRoundRect(r, rad, rad, p);
        p.setShader(null);

        // geometry
        float cx = r.centerX();
        float reelY = r.top + ch * 0.42f;
        float reelDX = cw * 0.24f;
        float lx = cx - reelDX, rx = cx + reelDX;
        float rHub = ch * 0.085f;
        float rMin = rHub * 1.5f, rMax = ch * 0.26f;
        float packL = lerp(rMin, rMax, 1f - progress);
        float packR = lerp(rMin, rMax, progress);

        // 3) album-art label strip across the centre, BEHIND the reels
        RectF label = new RectF(cx - cw * 0.30f, reelY - ch * 0.15f,
                cx + cw * 0.30f, reelY + ch * 0.15f);
        p.setColor(withAlpha(col.label, 0.95f));
        cv.drawRoundRect(label, rad * 0.4f, rad * 0.4f, p);
        if (art != null) {
            int save = cv.save();
            android.graphics.Path clip = new android.graphics.Path();
            clip.addRoundRect(label, rad * 0.4f, rad * 0.4f, android.graphics.Path.Direction.CW);
            cv.clipPath(clip);
            Matrix m = new Matrix();
            float s = Math.max(label.width() / art.getWidth(), label.height() / art.getHeight());
            m.setScale(s, s);
            m.postTranslate(label.centerX() - art.getWidth() * s / 2f,
                    label.centerY() - art.getHeight() * s / 2f);
            p.setShader(new BitmapShader(art, Shader.TileMode.CLAMP, Shader.TileMode.CLAMP));
            p.getShader().setLocalMatrix(m);
            cv.drawRect(label, p);
            p.setShader(null);
            cv.restoreToCount(save);
        }

        // 4) two reel wells (dark interior), sized not to overlap
        p.setColor(withAlpha(col.cavity, 0.92f));
        cv.drawCircle(lx, reelY, rMax * 1.08f, p);
        cv.drawCircle(rx, reelY, rMax * 1.08f, p);

        // 5) tape packs
        p.setColor(0xFF2A211C);
        cv.drawCircle(lx, reelY, packL, p);
        cv.drawCircle(rx, reelY, packR, p);

        // 6) hubs + sprocket teeth
        drawHub(cv, lx, reelY, rHub);
        drawHub(cv, rx, reelY, rHub);

        // 7) screws
        p.setColor(withAlpha(col.cavity, 0.8f));
        float sd = ch * 0.018f;
        cv.drawCircle(r.left + cw * 0.05f, r.top + ch * 0.08f, sd, p);
        cv.drawCircle(r.right - cw * 0.05f, r.top + ch * 0.08f, sd, p);
        cv.drawCircle(r.left + cw * 0.05f, r.bottom - ch * 0.08f, sd, p);
        cv.drawCircle(r.right - cw * 0.05f, r.bottom - ch * 0.08f, sd, p);

        // 8) title / artist under the cassette
        p.setColor(0xFFE4E7EA);
        p.setTextAlign(Paint.Align.CENTER);
        p.setFakeBoldText(true);
        p.setTextSize(ch * 0.11f);
        cv.drawText(ellip(title, 28), cx, r.bottom + ch * 0.20f, p);
        p.setFakeBoldText(false);
        p.setColor(0x99E4E7EA);
        p.setTextSize(ch * 0.09f);
        cv.drawText(ellip(artist, 32), cx, r.bottom + ch * 0.34f, p);
    }

    private void drawHub(Canvas cv, float x, float y, float rHub) {
        p.setColor(0xFFCDD2D7);
        cv.drawCircle(x, y, rHub, p);
        p.setColor(0xFF15181B);
        p.setStyle(Paint.Style.STROKE);
        p.setStrokeWidth(Math.max(2f, rHub * 0.14f));
        for (int i = 0; i < 6; i++) {
            double a = Math.PI * 2 * i / 6;
            cv.drawLine(x, y, x + (float) Math.cos(a) * rHub, y + (float) Math.sin(a) * rHub, p);
        }
        p.setStyle(Paint.Style.FILL);
        p.setColor(0xFF15181B);
        cv.drawCircle(x, y, rHub * 0.28f, p);
    }

    static int withAlpha(int color, float a) {
        return (Math.round(a * 255) << 24) | (color & 0x00FFFFFF);
    }

    static float lerp(float a, float b, float t) { return a + (b - a) * t; }

    static String ellip(String s, int n) {
        return s.length() <= n ? s : s.substring(0, n - 1) + "…";
    }
}
