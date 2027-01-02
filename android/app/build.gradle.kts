plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

// -PplayStore=true is the Google Play build (tools\release-windows.ps1 -Play). Same package name, and the permanent
// key is its upload key; Google signs what Play installs with its own key, so it and the GitHub APK do not install
// over each other. Play forbids apps that update themselves and requires a newer target.
val playStore = project.findProperty("playStore") == "true"

android {
    namespace = "com.crescendotime.tailprinttime"
    compileSdk = 36

    defaultConfig {
        applicationId = "com.crescendotime.tailprinttime"
        minSdk = 26
        targetSdk = if (playStore) 36 else 35
        versionCode = 1041400
        versionName = "1.4.14"
        buildConfigField("boolean", "PLAY_STORE", "$playStore")
    }
    buildFeatures { buildConfig = true }
    // takes the install permission out of the Play build
    if (playStore) sourceSets.getByName("release").manifest.srcFile("src/play/AndroidManifest.xml")
    // One permanent signing key, so a new APK installs over the old one. The workflow provides it from
    // repository secrets; without them Gradle falls back to the machine's own debug key.
    val keystore = System.getenv("ANDROID_KEYSTORE_FILE")
    if (!keystore.isNullOrEmpty()) {
        signingConfigs.getByName("debug") {
            storeFile = file(keystore)
            storePassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
            keyAlias = "tailprint"
            keyPassword = System.getenv("ANDROID_KEYSTORE_PASSWORD")
        }
    }
    // The released APK is a release build, signed with that same key so it installs over earlier ones.
    buildTypes {
        release {
            isMinifyEnabled = true
            isShrinkResources = true
            proguardFiles(
                getDefaultProguardFile("proguard-android-optimize.txt"),
                "proguard-rules.pro"
            )
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.16.0")
    implementation("androidx.activity:activity-ktx:1.10.1")
    implementation("androidx.appcompat:appcompat:1.7.1")
    implementation("com.google.android.material:material:1.14.0")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("androidx.work:work-runtime:2.9.1")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
