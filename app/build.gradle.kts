plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// Sürüm tek yerde: pc/surum.py (Windows kurulumu ve Android aynı sürümü taşır)
val surum: String = Regex("SURUM = \"([0-9.]+)\"").find(rootProject.file("pc/surum.py").readText())!!.groupValues[1]
val surumKodu: Int = surum.split(".").map { it.toInt() }.let { it[0] * 10000 + it[1] * 100 + it[2] }

// Sabit imza: KEYSTORE_PATH (CI, gizli KEYSTORE_BASE64'ten) tanımlıysa APK her derlemede aynı anahtarla imzalanır.
// Böylece yeni sürüm eskisinin üstüne kurulur. Tanımlı değilse geçici hata ayıklama anahtarı kullanılır.
val keystorePath: String? = System.getenv("KEYSTORE_PATH")?.takeIf { it.isNotBlank() }

android {
    namespace = "com.otomesaj.wa"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.otomesaj.wa"
        minSdk = 24
        targetSdk = 35
        versionCode = surumKodu
        versionName = surum
    }

    signingConfigs {
        if (keystorePath != null) {
            create("sabit") {
                storeFile = file(keystorePath)
                storePassword = System.getenv("KEYSTORE_PASSWORD")
                keyAlias = System.getenv("KEY_ALIAS")
                keyPassword = System.getenv("KEY_PASSWORD")
            }
        }
    }

    buildTypes {
        release {
            isMinifyEnabled = false
            if (keystorePath != null) signingConfig = signingConfigs.getByName("sabit")
        }
    }
    buildFeatures {
        buildConfig = true
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions {
        jvmTarget = "17"
    }
    packaging {
        resources {
            excludes += setOf("META-INF/NOTICE.md", "META-INF/LICENSE.md", "META-INF/NOTICE.txt", "META-INF/LICENSE.txt")
        }
    }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.lifecycle:lifecycle-runtime-ktx:2.8.7")
    implementation("androidx.documentfile:documentfile:1.0.1")
    implementation("androidx.recyclerview:recyclerview:1.3.2")
    implementation("org.jetbrains.kotlinx:kotlinx-coroutines-android:1.9.0")
    implementation("com.sun.mail:android-mail:1.6.7")
    implementation("com.sun.mail:android-activation:1.6.7")
}
