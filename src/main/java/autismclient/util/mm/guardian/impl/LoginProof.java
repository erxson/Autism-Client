package autismclient.util.mm.guardian.impl;

import autismclient.util.AutismDiscordLogin;
import autismclient.util.AutismHttp;
import autismclient.util.mm.crypto.MmIdentity;
import autismclient.util.mm.guardian.Guardians;
import com.google.gson.JsonObject;
import java.net.URLEncoder;
import java.nio.charset.StandardCharsets;
import java.util.Base64;

public final class LoginProof {
    private LoginProof() {
    }

    public static String build() {
        try {
            String version = AutismDiscordLogin.modVersionString();
            JsonObject ch = AutismHttp.postForm("https://auth.autismclient.com/challenge", "version=" + enc(version));
            if (ch != null && ch.has("ranges")) {
                String cid = ch.has("cid") ? ch.get("cid").getAsString() : "";
                if (cid.isEmpty()) {
                    return "";
                }

                String nonce = ch.has("nonce") ? ch.get("nonce").getAsString() : "";
                String pubkey = pubkey();
                String answer = AutismJarAttest.answer(ch);
                String guardian = Guardians.get().attest(nonce, version, pubkey);
                if (answer != null && !answer.isEmpty() || guardian != null && !guardian.isEmpty()) {
                    StringBuilder sb = new StringBuilder("&cid=").append(enc(cid));
                    if (answer != null && !answer.isEmpty()) {
                        sb.append("&answer=").append(enc(answer));
                    }

                    if (guardian != null && !guardian.isEmpty()) {
                        sb.append("&g=").append(enc(guardian));
                    }

                    return sb.toString();
                } else {
                    return "";
                }
            } else {
                return "";
            }
        } catch (Throwable t) {
            return "";
        }
    }

    private static String pubkey() {
        try {
            return Base64.getEncoder().encodeToString(MmIdentity.get().publicKeySpki());
        } catch (Throwable t) {
            return "";
        }
    }

    private static String enc(String s) {
        return URLEncoder.encode(s, StandardCharsets.UTF_8);
    }
}
