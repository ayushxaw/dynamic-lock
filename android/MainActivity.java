package org.dynamiclock.companion;

import android.Manifest;
import android.app.Activity;
import android.content.ClipData;
import android.content.ClipDescription;
import android.content.ClipboardManager;
import android.content.Intent;
import android.content.pm.PackageManager;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.PersistableBundle;
import android.view.View;
import android.view.WindowInsets;
import android.widget.Button;
import android.widget.ImageView;
import android.widget.LinearLayout;
import android.widget.ScrollView;
import android.widget.TextView;
import java.security.SecureRandom;

public final class MainActivity extends Activity {
    private final Handler handler = new Handler(Looper.getMainLooper());
    private TextView presenceStatus;
    private final Runnable refreshStatus = new Runnable() {
        @Override public void run() {
            presenceStatus.setText(BeaconService.currentStatus);
            handler.postDelayed(this, 750);
        }
    };

    @Override public void onCreate(Bundle state) {
        super.onCreate(state);
        int secure = android.view.WindowManager.LayoutParams.FLAG_SECURE;
        getWindow().setFlags(secure, secure);
        LinearLayout layout = new LinearLayout(this);
        layout.setOrientation(LinearLayout.VERTICAL);
        int padding = Math.round(24 * getResources().getDisplayMetrics().density);
        layout.setPadding(padding, padding, padding, padding);
        ScrollView scroll = new ScrollView(this);
        scroll.addView(layout);
        scroll.setOnApplyWindowInsetsListener((view, insets) -> {
            android.graphics.Insets bars = insets.getInsets(WindowInsets.Type.systemBars()
                    | WindowInsets.Type.displayCutout());
            view.setPadding(bars.left, bars.top, bars.right, bars.bottom);
            return WindowInsets.CONSUMED;
        });
        ImageView logo = new ImageView(this);
        logo.setImageResource(R.drawable.ic_dynamic_lock);
        logo.setImportantForAccessibility(View.IMPORTANT_FOR_ACCESSIBILITY_NO);
        layout.addView(logo, new LinearLayout.LayoutParams(padding * 3, padding * 3));
        TextView title = new TextView(this);
        title.setTextSize(30);
        title.setTypeface(null, android.graphics.Typeface.BOLD);
        title.setText("Dynamic Lock");
        layout.addView(title);
        TextView intro = new TextView(this);
        intro.setTextSize(16);
        intro.setText("Use this phone to lock your Ubuntu laptop when you walk away.");
        layout.addView(intro);
        presenceStatus = new TextView(this);
        presenceStatus.setTextSize(16);
        presenceStatus.setPadding(0, padding, 0, padding / 2);
        layout.addView(presenceStatus);
        String key = getSharedPreferences("private", MODE_PRIVATE).getString("key", null);
        if (key == null) {
            byte[] random = new byte[16];
            new SecureRandom().nextBytes(random);
            StringBuilder hex = new StringBuilder();
            for (byte value : random) hex.append(String.format(java.util.Locale.ROOT, "%02x", value & 255));
            key = hex.toString();
            getSharedPreferences("private", MODE_PRIVATE).edit().putString("key", key).apply();
        }
        final String setupKey = key;
        TextView secret = new TextView(this);
        secret.setTypeface(android.graphics.Typeface.MONOSPACE);
        secret.setVisibility(View.GONE);
        Button copy = new Button(this);
        copy.setText("Copy setup key");
        copy.setVisibility(View.GONE);
        copy.setOnClickListener(view -> {
            ClipData clip = ClipData.newPlainText("Dynamic Lock setup key", setupKey);
            PersistableBundle extras = new PersistableBundle();
            extras.putBoolean(ClipDescription.EXTRA_IS_SENSITIVE, true);
            clip.getDescription().setExtras(extras);
            getSystemService(ClipboardManager.class).setPrimaryClip(clip);
            if (android.os.Build.VERSION.SDK_INT < 33) {
                android.widget.Toast.makeText(this, "Setup key copied", 0).show();
            }
        });
        Button reveal = new Button(this);
        reveal.setText("Show laptop setup key");
        reveal.setOnClickListener(view -> {
            boolean show = secret.length() == 0;
            secret.setText(show ? setupKey : "");
            secret.setVisibility(show ? View.VISIBLE : View.GONE);
            copy.setVisibility(show ? View.VISIBLE : View.GONE);
            reveal.setText(show ? "Hide laptop setup key" : "Show laptop setup key");
        });
        Button start = new Button(this);
        start.setText("Start Bluetooth presence");
        start.setOnClickListener(view -> startPresence());
        layout.addView(start);
        Button stop = new Button(this);
        stop.setText("Stop Bluetooth presence");
        stop.setOnClickListener(view -> new android.app.AlertDialog.Builder(this)
                .setTitle("Stop Bluetooth presence?")
                .setMessage("Your laptop may treat this as departure. Pause Dynamic Lock on Ubuntu first if you plan to keep using it.")
                .setNegativeButton("Cancel", null)
                .setPositiveButton("Stop presence", (dialog, button) ->
                        stopService(new Intent(this, BeaconService.class)))
                .show());
        layout.addView(stop);
        layout.addView(reveal);
        layout.addView(secret);
        layout.addView(copy);
        setContentView(scroll);
    }

    @Override protected void onResume() {
        super.onResume();
        handler.post(refreshStatus);
    }

    @Override protected void onPause() {
        handler.removeCallbacks(refreshStatus);
        super.onPause();
    }

    private void startPresence() {
        java.util.ArrayList<String> permissions = new java.util.ArrayList<>();
        for (String permission : new String[]{Manifest.permission.BLUETOOTH_ADVERTISE,
                Manifest.permission.BLUETOOTH_CONNECT, Manifest.permission.POST_NOTIFICATIONS}) {
            if (permission.equals(Manifest.permission.POST_NOTIFICATIONS) && android.os.Build.VERSION.SDK_INT < 33) continue;
            if (checkSelfPermission(permission) != PackageManager.PERMISSION_GRANTED) permissions.add(permission);
        }
        if (permissions.isEmpty()) launch();
        else requestPermissions(permissions.toArray(new String[0]), 1);
    }

    @Override public void onRequestPermissionsResult(int request, String[] permissions, int[] results) {
        super.onRequestPermissionsResult(request, permissions, results);
        if (request == 1) launch();
    }

    private void launch() {
        if (checkSelfPermission(Manifest.permission.BLUETOOTH_ADVERTISE) == PackageManager.PERMISSION_GRANTED
                && checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) == PackageManager.PERMISSION_GRANTED) {
            startForegroundService(new Intent(this, BeaconService.class));
            android.widget.Toast.makeText(this, "Check the Dynamic Lock notification for Bluetooth status", 0).show();
        } else {
            android.widget.Toast.makeText(this, "Allow Nearby devices to start Bluetooth presence", 1).show();
        }
    }
}
