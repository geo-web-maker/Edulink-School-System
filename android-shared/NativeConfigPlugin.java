package __PACKAGE__;

import android.content.Context;
import android.content.SharedPreferences;
import com.getcapacitor.JSObject;
import com.getcapacitor.Plugin;
import com.getcapacitor.PluginCall;
import com.getcapacitor.PluginMethod;
import com.getcapacitor.annotation.CapacitorPlugin;
import java.io.ByteArrayOutputStream;
import java.io.InputStream;
import java.nio.charset.StandardCharsets;

/** Immutable per-school app identity supplied inside the signed APK, never the OTA web bundle. */
@CapacitorPlugin(name = "EduLinkConfig")
public class NativeConfigPlugin extends Plugin {
    private static final String PREFS = "edulink_native_config";
    private static final String CONFIG = "config_json";

    @PluginMethod
    public void getConfig(PluginCall call) {
        try {
            SharedPreferences preferences = getContext().getSharedPreferences(PREFS, Context.MODE_PRIVATE);
            String config = preferences.getString(CONFIG, null);
            if (config == null || config.isEmpty()) {
                try (InputStream input = getContext().getAssets().open("native-config.json");
                     ByteArrayOutputStream output = new ByteArrayOutputStream()) {
                    byte[] buffer = new byte[4096];
                    int read;
                    while ((read = input.read(buffer)) != -1) output.write(buffer, 0, read);
                    if (output.size() == 0 || output.size() > 64 * 1024) {
                        throw new IllegalStateException("Native configuration is empty or too large");
                    }
                    config = new String(output.toByteArray(), StandardCharsets.UTF_8);
                }
                // Persist once. A web bundle cannot replace this value.
                if (!preferences.edit().putString(CONFIG, config).commit()) {
                    throw new IllegalStateException("Could not persist native school configuration");
                }
            }
            call.resolve(new JSObject(config));
        } catch (Exception error) {
            call.reject("EduLink native configuration is unavailable", error);
        }
    }
}
