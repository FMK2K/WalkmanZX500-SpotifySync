package com.feisalk.walkmanskin;

import android.app.Activity;
import android.content.ComponentName;
import android.content.Intent;
import android.graphics.Bitmap;
import android.graphics.Color;
import android.media.MediaMetadata;
import android.media.session.MediaController;
import android.media.session.MediaSessionManager;
import android.media.session.PlaybackState;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;

import java.util.List;

/**
 * M1: Sony MediaSession bridge probe. Grants nothing itself — the user (or adb)
 * enables SonyListener in Notification access. Then this dumps every active
 * session's state + metadata to the screen AND to logcat (tag "WALKMANSKIN"),
 * so we can confirm whether Sony delivers METADATA_KEY_DURATION and a real
 * album-art Bitmap (the open Phase 0 residual).
 */
public class MainActivity extends Activity {

    static final String TAG = "WALKMANSKIN";
    static final String SONY = "com.sony.walkman.highresmediaplayer";

    TextView out;
    final Handler ui = new Handler(Looper.getMainLooper());

    @Override
    protected void onCreate(Bundle b) {
        super.onCreate(b);

        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setBackgroundColor(0xFF1B1E21);
        int pad = (int) (12 * getResources().getDisplayMetrics().density);
        root.setPadding(pad, pad, pad, pad);

        Button grant = new Button(this);
        grant.setText("Grant notification access");
        grant.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) {
                startActivity(new Intent(Settings.ACTION_NOTIFICATION_LISTENER_SETTINGS));
            }
        });
        root.addView(grant);

        Button refresh = new Button(this);
        refresh.setText("Refresh session dump");
        refresh.setOnClickListener(new View.OnClickListener() {
            public void onClick(View v) { dump(); }
        });
        root.addView(refresh);

        out = new TextView(this);
        out.setTextColor(0xFFE4E7EA);
        out.setTextSize(12);
        out.setTypeface(android.graphics.Typeface.MONOSPACE);
        ScrollView sv = new ScrollView(this);
        sv.addView(out);
        root.addView(sv);

        setContentView(root);
    }

    @Override
    protected void onResume() {
        super.onResume();
        ui.postDelayed(new Runnable() {   // give the listener a moment after a grant
            public void run() { dump(); }
        }, 300);
    }

    void dump() {
        StringBuilder s = new StringBuilder();
        try {
            MediaSessionManager msm = getSystemService(MediaSessionManager.class);
            ComponentName cn = new ComponentName(this, SonyListener.class);
            List<MediaController> list = msm.getActiveSessions(cn);
            s.append("Active sessions: ").append(list.size()).append("\n\n");
            for (MediaController c : list) {
                boolean sony = SONY.equals(c.getPackageName());
                s.append(sony ? ">>> " : "    ").append(c.getPackageName()).append("\n");

                PlaybackState ps = c.getPlaybackState();
                if (ps != null) {
                    s.append("  state=").append(ps.getState())
                     .append(" pos=").append(ps.getPosition())
                     .append(" speed=").append(ps.getPlaybackSpeed())
                     .append(" actions=").append(ps.getActions()).append("\n");
                    s.append("  seek=").append((ps.getActions() & PlaybackState.ACTION_SEEK_TO) != 0)
                     .append("\n");
                }

                MediaMetadata m = c.getMetadata();
                if (m != null) {
                    long dur = m.getLong(MediaMetadata.METADATA_KEY_DURATION);
                    s.append("  title=").append(m.getString(MediaMetadata.METADATA_KEY_TITLE)).append("\n");
                    s.append("  artist=").append(m.getString(MediaMetadata.METADATA_KEY_ARTIST)).append("\n");
                    s.append("  album=").append(m.getString(MediaMetadata.METADATA_KEY_ALBUM)).append("\n");
                    s.append("  DURATION=").append(dur).append(" ms")
                     .append(dur > 0 ? "  <-- usable" : "  <-- MISSING").append("\n");
                    s.append("  artBitmap=").append(bmp(m, MediaMetadata.METADATA_KEY_ALBUM_ART))
                     .append("  art=").append(bmp(m, MediaMetadata.METADATA_KEY_ART)).append("\n");
                } else {
                    s.append("  (no metadata)\n");
                }
                s.append("\n");
            }
        } catch (SecurityException e) {
            s.append("NOT GRANTED yet — enable \"Walkman Skin\" in Notification access,\n")
             .append("then press Refresh.\n(").append(e.getMessage()).append(")");
        } catch (Exception e) {
            s.append("ERROR: ").append(e);
        }
        String text = s.toString();
        out.setText(text);
        Log.i(TAG, "\n" + text);
    }

    static String bmp(MediaMetadata m, String key) {
        Bitmap bm = m.getBitmap(key);
        return bm == null ? "null" : (bm.getWidth() + "x" + bm.getHeight());
    }
}
