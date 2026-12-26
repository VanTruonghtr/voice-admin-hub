package com.voiceadmin.hub.core

import org.json.JSONObject
import java.net.DatagramPacket
import java.net.DatagramSocket
import java.net.InetAddress
import java.net.SocketTimeoutException

data class DiscoveredHost(val ip: String, val port: Int, val name: String)

/** Quét UDP broadcast cổng 8766 để tự tìm laptop trên cùng mạng Wi-Fi không cần gõ IP. */
object LanDiscovery {
    private const val DISCOVERY_PORT = 8766
    private val PROBE = "VAH_DISCOVER".toByteArray(Charsets.UTF_8)

    fun probe(timeoutMs: Int = 1800): DiscoveredHost? {
        var sock: DatagramSocket? = null
        return try {
            sock = DatagramSocket().apply {
                broadcast = true
                soTimeout = timeoutMs
            }
            val pkt = DatagramPacket(PROBE, PROBE.size, InetAddress.getByName("255.255.255.255"), DISCOVERY_PORT)
            sock.send(pkt)
            val buf = ByteArray(1024)
            val resp = DatagramPacket(buf, buf.size)
            sock.receive(resp)
            val text = String(resp.data, 0, resp.length, Charsets.UTF_8)
            val o = JSONObject(text)
            if (o.optInt("vah") != 1) return null
            val ip = o.optString("ip").ifBlank { resp.address?.hostAddress ?: "" }
            val port = o.optInt("port", 8765)
            val name = o.optString("host", ip)
            if (ip.isBlank()) null else DiscoveredHost(ip, port, name)
        } catch (_: SocketTimeoutException) {
            null
        } catch (_: Exception) {
            null
        } finally {
            runCatching { sock?.close() }
        }
    }
}
