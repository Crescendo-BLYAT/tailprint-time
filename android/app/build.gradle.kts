plugins {
    id("com.android.application")
    id("org.jetbrains.kotlin.android")
}

android {
    namespace = "com.crescendo.tailprinttime"
    compileSdk = 35

    defaultConfig {
        applicationId = "com.crescendo.tailprinttime"
        minSdk = 26
        targetSdk = 35
        versionCode = 10406
        versionName = "1.4.6"
    }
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
            signingConfig = signingConfigs.getByName("debug")
        }
    }
    // No Google-encrypted dependency list in the APK; F-Droid does not accept it
    dependenciesInfo {
        includeInApk = false
        includeInBundle = false
    }
    compileOptions {
        sourceCompatibility = JavaVersion.VERSION_17
        targetCompatibility = JavaVersion.VERSION_17
    }
    kotlinOptions { jvmTarget = "17" }
}

dependencies {
    implementation("androidx.core:core-ktx:1.13.1")
    implementation("androidx.appcompat:appcompat:1.7.0")
    implementation("com.google.android.material:material:1.12.0")
    implementation("androidx.swiperefreshlayout:swiperefreshlayout:1.1.0")
    implementation("com.squareup.okhttp3:okhttp:4.12.0")
    implementation("com.journeyapps:zxing-android-embedded:4.3.0")
}
