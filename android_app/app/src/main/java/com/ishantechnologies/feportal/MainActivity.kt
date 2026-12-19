package com.ishantechnologies.feportal

import android.Manifest
import android.annotation.SuppressLint
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Color
import android.location.LocationManager
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.provider.Settings
import android.view.Gravity
import android.webkit.*
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import androidx.activity.result.contract.ActivityResultContracts
import androidx.appcompat.app.AppCompatActivity
import androidx.core.content.ContextCompat

class MainActivity : AppCompatActivity() {
    private var webView: WebView? = null
    private var fileCb: ValueCallback<Array<Uri>>? = null
    private val portalUrl = "https://ishan-fe-app-22eghyuoykdu4ugluqvis4.streamlit.app/?native_apk=1"

    private val fileChooser = registerForActivityResult(ActivityResultContracts.StartActivityForResult()) { res ->
        fileCb?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(res.resultCode, res.data))
        fileCb = null
    }

    private val fgPermLauncher = registerForActivityResult(ActivityResultContracts.RequestMultiplePermissions()) {
        checkAndGateApp()
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val perms = mutableListOf(
            Manifest.permission.ACCESS_FINE_LOCATION,
            Manifest.permission.ACCESS_COARSE_LOCATION,
            Manifest.permission.CAMERA
        )
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            perms.add(Manifest.permission.POST_NOTIFICATIONS)
        }
        fgPermLauncher.launch(perms.toTypedArray())
    }

    override fun onResume() {
        super.onResume()
        checkAndGateApp()
    }

    private fun hasAllTimeLocation(): Boolean {
        val fineOk = ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_FINE_LOCATION) == PackageManager.PERMISSION_GRANTED
        val bgOk = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            ContextCompat.checkSelfPermission(this, Manifest.permission.ACCESS_BACKGROUND_LOCATION) == PackageManager.PERMISSION_GRANTED
        } else true
        return fineOk && bgOk
    }

    private fun isGpsEnabled(): Boolean {
        val lm = getSystemService(Context.LOCATION_SERVICE) as LocationManager
        return lm.isProviderEnabled(LocationManager.GPS_PROVIDER) || lm.isProviderEnabled(LocationManager.NETWORK_PROVIDER)
    }

    private fun checkAndGateApp() {
        if (!hasAllTimeLocation()) {
            showGateScreen(
                title = "Background Location Required",
                msg = "To enter Ishan FE Portal, Location permission MUST be set to 'Allow all the time'.\n\nTap below → Permissions → Location → Allow all the time.",
                btnText = "Open App Location Settings",
                onClick = {
                    val intent = Intent(Settings.ACTION_APPLICATION_DETAILS_SETTINGS, Uri.fromParts("package", packageName, null))
                    startActivity(intent)
                }
            )
            return
        }

        if (!isGpsEnabled()) {
            showGateScreen(
                title = "Phone GPS / Location is OFF",
                msg = "Please turn ON your phone's Location / GPS toggle before entering Ishan FE Portal.",
                btnText = "Turn ON Location / GPS",
                onClick = { startActivity(Intent(Settings.ACTION_LOCATION_SOURCE_SETTINGS)) }
            )
            return
        }

        if (webView == null) {
            initPortalWebView()
        }
    }

    private fun showGateScreen(title: String, msg: String, btnText: String, onClick: () -> Unit) {
        webView = null
        val layout = LinearLayout(this).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setPadding(64, 64, 64, 64)
            setBackgroundColor(Color.parseColor("#0F172A"))
        }
        val tvTitle = TextView(this).apply {
            text = "📍 $title"
            textSize = 22f
            setTextColor(Color.WHITE)
            gravity = Gravity.CENTER
        }
        val tvMsg = TextView(this).apply {
            text = msg
            textSize = 15f
            setTextColor(Color.parseColor("#CBD5E1"))
            gravity = Gravity.CENTER
            setPadding(0, 32, 0, 48)
        }
        val btn = Button(this).apply {
            text = btnText
            setBackgroundColor(Color.parseColor("#DC2626"))
            setTextColor(Color.WHITE)
            setPadding(40, 24, 40, 24)
            setOnClickListener { onClick() }
        }
        layout.addView(tvTitle)
        layout.addView(tvMsg)
        layout.addView(btn)
        setContentView(layout)
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun initPortalWebView() {
        val wv = WebView(this)
        webView = wv
        setContentView(wv)
        wv.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            setGeolocationEnabled(true)
            allowFileAccess = true
            userAgentString = "$userAgentString IshanFE_Android_APK"
        }
        wv.addJavascriptInterface(WebAppBridge(), "AndroidBridge")
        wv.webViewClient = object : WebViewClient() {
            override fun doUpdateVisitedHistory(view: WebView?, url: String?, isReload: Boolean) {
                super.doUpdateVisitedHistory(view, url, isReload)
                checkUrlForTracking(url)
            }
            override fun onPageFinished(view: WebView?, url: String?) {
                super.onPageFinished(view, url)
                checkUrlForTracking(url)
            }
        }
        wv.webChromeClient = object : WebChromeClient() {
            override fun onGeolocationPermissionsShowPrompt(origin: String?, cb: GeolocationPermissions.Callback?) {
                cb?.invoke(origin, true, false)
            }
            override fun onShowFileChooser(w: WebView?, cb: ValueCallback<Array<Uri>>?, params: FileChooserParams?): Boolean {
                fileCb = cb
                params?.createIntent()?.let { fileChooser.launch(it) }
                return true
            }
        }
        wv.loadUrl(portalUrl)
    }

    private fun checkUrlForTracking(url: String?) {
        if (url == null) return
        val uri = Uri.parse(url)
        val track = uri.getQueryParameter("bg_track") ?: return
        if (track == "1") {
            val empId = uri.getQueryParameter("bg_emp") ?: return
            val empName = uri.getQueryParameter("bg_name") ?: empId
            val zone = uri.getQueryParameter("bg_zone") ?: ""
            val city = uri.getQueryParameter("bg_city") ?: ""
            val svc = Intent(this, LocationTrackingService::class.java).apply {
                putExtra("empId", empId); putExtra("empName", empName); putExtra("zone", zone); putExtra("city", city)
            }
            ContextCompat.startForegroundService(this, svc)
        } else if (track == "0") {
            getSharedPreferences("ishan_fe_prefs", Context.MODE_PRIVATE).edit().clear().apply()
            stopService(Intent(this, LocationTrackingService::class.java))
        }
    }
    inner class WebAppBridge {
        @JavascriptInterface
        fun startTracking(empId: String, empName: String, zone: String, city: String) {
            val svc = Intent(this@MainActivity, LocationTrackingService::class.java).apply {
                putExtra("empId", empId); putExtra("empName", empName); putExtra("zone", zone); putExtra("city", city)
            }
            ContextCompat.startForegroundService(this@MainActivity, svc)
        }
        @JavascriptInterface
        fun stopTracking() { getSharedPreferences("ishan_fe_prefs", Context.MODE_PRIVATE).edit().clear().apply(); stopService(Intent(this@MainActivity, LocationTrackingService::class.java)) }
    }
}






