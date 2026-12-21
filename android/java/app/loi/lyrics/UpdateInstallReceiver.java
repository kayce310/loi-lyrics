package app.loi.lyrics;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.pm.PackageInstaller;
import android.os.Build;

/**
 * Receives the PackageInstaller session results for the in-app update and
 * reopens the app after Android replaces it (MY_PACKAGE_REPLACED).
 *
 * The status callback is an explicit intent sent by the system to this app's
 * own receiver; it is never exported.
 */
public class UpdateInstallReceiver extends BroadcastReceiver {
    static final String ACTION_STATUS = "app.loi.lyrics.UPDATE_STATUS";

    @Override
    public void onReceive(Context ctx, Intent intent) {
        if (ctx == null || intent == null) return;
        String action = intent.getAction();
        if (Intent.ACTION_MY_PACKAGE_REPLACED.equals(action)) {
            MainActivity.onPackageReplaced(ctx);
            return;
        }
        if (!ACTION_STATUS.equals(action)) return;
        int status = intent.getIntExtra(PackageInstaller.EXTRA_STATUS, PackageInstaller.STATUS_FAILURE);
        String message = intent.getStringExtra(PackageInstaller.EXTRA_STATUS_MESSAGE);
        if (status == PackageInstaller.STATUS_PENDING_USER_ACTION) {
            // The system wants one confirmation (Android < 12, first update on
            // some ROMs, or "Install unknown apps" not allowed yet). Open the
            // installer's own confirmation dialog.
            Object extra = null;
            try {
                if (Build.VERSION.SDK_INT >= 33) {
                    extra = intent.getParcelableExtra(Intent.EXTRA_INTENT, Intent.class);
                } else {
                    extra = intent.getParcelableExtra(Intent.EXTRA_INTENT);
                }
            } catch (Exception ignored) { }
            MainActivity.onUpdateSessionStatus(ctx, status, message);
            if (extra instanceof Intent) {
                try {
                    Intent confirm = (Intent) extra;
                    confirm.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK);
                    ctx.startActivity(confirm);
                } catch (Exception e) {
                    MainActivity.onUpdateSessionStatus(ctx, PackageInstaller.STATUS_FAILURE,
                            "Không mở được hộp thoại xác nhận cài đặt.");
                }
            }
            return;
        }
        MainActivity.onUpdateSessionStatus(ctx, status, message);
    }
}
