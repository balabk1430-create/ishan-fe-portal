package com.ishantechnologies.feportal

import android.annotation.SuppressLint
import android.app.*
import android.content.Context
import android.content.Intent
import android.os.*
import androidx.core.app.NotificationCompat
import com.google.android.gms.location.*
import okhttp3.MediaType.Companion.toMediaType
import okhttp3.OkHttpClient
import okhttp3.Request
import okhttp3.RequestBody.Companion.toRequestBody
import org.json.JSONArray
import org.json.JSONObject
import java.text.SimpleDateFormat
import java.util.*
import java.util.concurrent.Executors

class LocationTrackingService : Service() {
    private lateinit var fusedClient: FusedLocationProviderClient
    private lateinit var locationCallback: LocationCallback
    private val httpClient = OkHttpClient()
    private val executor = Executors.newSingleThreadExecutor()
    private val tursoUrl = "https://ishan-fe-portal-balabk.aws-ap-south-1.turso.io/v2/pipeline"
    private val tursoToken = "eyJhbGciOiJFZERTQSIsInR5cCI6IkpXVCJ9.eyJhIjoicnciLCJpYXQiOjE3OTcwODA0ODksImlkIjoiMDFhMjZhNTctOTgwMS03MGIxLTk5MmUtMWRlN2RlMDgzNzNlIiwia2lkIjoiT2RRcnNmZ3dtd19NM25odXctek45YS1lNXhsRWxBT1lUcFo4bHhqamw3byIsInJpZCI6IjNmYTEyYTgwLTQ4YzktNDA1NC1hZGUwLWI0NGY4NTE1YjAzZSJ9.ljdbKQpR-vSeFFmWIUqt9UyLRYksbLpa0T1Lj6nM-eTO7Jqpgs1uXc0o5O1HqMa4RU5z7_5QT3tDNJEmN8__Bg"

    override fun onCreate() {
        super.onCreate()
        fusedClient = LocationServices.getFusedLocationProviderClient(this)
        val gpsReceiver = object : android.content.BroadcastReceiver() {
            override fun onReceive(ctx: Context?, intent: Intent?) {
                val lm = getSystemService(Context.LOCATION_SERVICE) as android.location.LocationManager
                val on = lm.isProviderEnabled(android.location.LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(android.location.LocationManager.NETWORK_PROVIDER)
                val nm = getSystemService(NotificationManager::class.java)
                if (!on) {
                    if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
                        val alertCh = NotificationChannel("ishan_gps_alert", "GPS Off Alerts", NotificationManager.IMPORTANCE_HIGH)
                        nm.createNotificationChannel(alertCh)
                    }
                    val alertNotif = NotificationCompat.Builder(this@LocationTrackingService, "ishan_gps_alert")
                        .setContentTitle("⚠️ GPS / Location Turned OFF!")
                        .setContentText("Your duty GPS is OFF. Turn ON Location immediately!")
                        .setSmallIcon(android.R.drawable.ic_dialog_alert)
                        .setPriority(NotificationCompat.PRIORITY_HIGH)
                        .setOngoing(true)
                        .build()
                    nm.notify(1002, alertNotif)
                } else {
                    nm.cancel(1002)
                }
            }
        }
        registerReceiver(gpsReceiver, android.content.IntentFilter(android.location.LocationManager.PROVIDERS_CHANGED_ACTION))
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            val ch = NotificationChannel("ishan_gps_ch", "Ishan FE GPS", NotificationManager.IMPORTANCE_LOW)
            getSystemService(NotificationManager::class.java).createNotificationChannel(ch)
        }
    }

    @SuppressLint("MissingPermission")
    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        val prefs = getSharedPreferences("ishan_fe_prefs", Context.MODE_PRIVATE)
        val empId = intent?.getStringExtra("empId") ?: prefs.getString("empId", "") ?: ""
        val empName = intent?.getStringExtra("empName") ?: prefs.getString("empName", "") ?: ""
        val zone = intent?.getStringExtra("zone") ?: prefs.getString("zone", "") ?: ""
        val city = intent?.getStringExtra("city") ?: prefs.getString("city", "") ?: ""
        if (empId.isNotEmpty()) {
            prefs.edit().putString("empId", empId).putString("empName", empName).putString("zone", zone).putString("city", city).apply()
        }
        val notif = NotificationCompat.Builder(this, "ishan_gps_ch")
            .setContentTitle("Ishan FE — Background GPS Active")
            .setContentText("Live duty tracking running for $empName ($empId)")
            .setSmallIcon(android.R.drawable.ic_menu_mylocation)
            .setOngoing(true)
            .build()
        startForeground(1001, notif)

        val req = LocationRequest.Builder(Priority.PRIORITY_HIGH_ACCURACY, 60_000L).setMinUpdateIntervalMillis(30_000L).build()
        locationCallback = object : LocationCallback() {
            override fun onLocationResult(result: LocationResult) {
                val loc = result.lastLocation ?: return
                if (empId.isNotEmpty()) pushToTurso(empId, empName, zone, city, loc.latitude, loc.longitude)
            }
        }
        fusedClient.requestLocationUpdates(req, locationCallback, Looper.getMainLooper())
        return START_STICKY
    }

    private fun pushToTurso(empId: String, name: String, zone: String, city: String, lat: Double, lon: Double) {
        executor.execute {
            try {
                val sdf = SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US)
                sdf.timeZone = TimeZone.getTimeZone("Asia/Kolkata")
                val ts = sdf.format(Date())
                val s1 = "INSERT OR REPLACE INTO EngineerLocations (EmployeeID, EngineerName, Zone, City, Latitude, Longitude, VisitStatus, LastUpdated) VALUES ('$empId', '${name.replace("'", "''")}', '$zone', '${city.replace("'", "''")}', $lat, $lon, 'In Active Visit (BG)', '$ts');"
                val s2 = "INSERT INTO LocationHistory (EmployeeID, EngineerName, Zone, Latitude, Longitude, RecordedAt) VALUES ('$empId', '${name.replace("'", "''")}', '$zone', $lat, $lon, '$ts');"
                val payload = JSONObject().put("requests", JSONArray()
                    .put(JSONObject().put("type", "execute").put("stmt", JSONObject().put("sql", s1)))
                    .put(JSONObject().put("type", "execute").put("stmt", JSONObject().put("sql", s2)))
                    .put(JSONObject().put("type", "close"))
                ).toString()
                val req = Request.Builder().url(tursoUrl).addHeader("Authorization", "Bearer $tursoToken")
                    .post(payload.toRequestBody("application/json".toMediaType())).build()
                httpClient.newCall(req).execute().close()
            } catch (_: Exception) {}
        }
    }

    override fun onTaskRemoved(rootIntent: Intent?) {
        val prefs = getSharedPreferences("ishan_fe_prefs", Context.MODE_PRIVATE)
        val empId = prefs.getString("empId", "") ?: ""
        if (empId.isNotEmpty()) {
            val restartIntent = Intent(applicationContext, LocationTrackingService::class.java).apply {
                putExtra("empId", empId)
                putExtra("empName", prefs.getString("empName", "") ?: "")
                putExtra("zone", prefs.getString("zone", "") ?: "")
                putExtra("city", prefs.getString("city", "") ?: "")
            }
            val pending = PendingIntent.getService(
                applicationContext, 1005, restartIntent,
                PendingIntent.FLAG_ONE_SHOT or PendingIntent.FLAG_IMMUTABLE
            )
            val am = getSystemService(Context.ALARM_SERVICE) as AlarmManager
            am.set(AlarmManager.ELAPSED_REALTIME_WAKEUP, SystemClock.elapsedRealtime() + 2000L, pending)
        }
        super.onTaskRemoved(rootIntent)
    }
    fun clearDutySession() { getSharedPreferences("ishan_fe_prefs", Context.MODE_PRIVATE).edit().clear().apply() }
    override fun onDestroy() {
        if (::locationCallback.isInitialized) fusedClient.removeLocationUpdates(locationCallback)
        super.onDestroy()
    }
    override fun onBind(intent: Intent?): IBinder? = null
}


