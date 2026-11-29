package autismclient.util.mm.guardian.impl;

import autismclient.util.mm.crypto.MmCrypto;
import autismclient.util.mm.guardian.Guardian;
import java.nio.charset.StandardCharsets;
import java.util.Arrays;
import java.util.Base64;

public final class OfficialGuardian implements Guardian {
    @Override
    public boolean isOfficial() {
        return true;
    }

    @Override
    public String attest(String nonceB64, String version, String pubkeyB64) {
        byte[] kb = null;

        try {
            kb = K.k();
            if (kb != null && kb.length != 0) {
                String ev = InjectionScan.evidence().toString();
                String msg = nz(nonceB64) + "\n" + nz(version) + "\n" + nz(pubkeyB64) + "\n" + ev;
                String sig = MmCrypto.hex(MmCrypto.hmacSha256(kb, msg.getBytes(StandardCharsets.UTF_8)));
                String evB64 = Base64.getUrlEncoder().withoutPadding().encodeToString(ev.getBytes(StandardCharsets.UTF_8));
                return evB64 + "." + sig;
            } else {
                return null;
            }
        } catch (Throwable t) {
            return null;
        } finally {
            if (kb != null) {
                Arrays.fill(kb, (byte)0);
            }
        }
    }

    @Override
    public byte[] unwrapKey(byte[] wrapped, byte[] info) {
        byte[] kb = null;

        try {
            if (wrapped != null && wrapped.length >= 28 && info != null) {
                kb = K.k();
                if (kb != null && kb.length != 0) {
                    byte[] key = MmCrypto.hkdf(MmCrypto.utf8("autism/guardian/kd/v1"), kb, new String(info, StandardCharsets.UTF_8), 32);
                    byte[] nonce = Arrays.copyOfRange(wrapped, 0, 12);
                    byte[] ct = Arrays.copyOfRange(wrapped, 12, wrapped.length);
                    return MmCrypto.aesGcmOpen(key, nonce, ct, null);
                } else {
                    return null;
                }
            } else {
                return null;
            }
        } catch (Throwable t) {
            return null;
        } finally {
            if (kb != null) {
                Arrays.fill(kb, (byte)0);
            }
        }
    }

    private static String nz(String s) {
        return s == null ? "" : s;
    }
}
