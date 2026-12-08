package com.charles.photobooth.monetization

import android.app.Activity
import android.content.Context
import com.google.android.gms.ads.MobileAds
import com.google.android.ump.ConsentInformation
import com.google.android.ump.ConsentRequestParameters
import com.google.android.ump.UserMessagingPlatform

/**
 * Ads start only after Google's consent form (UMP) has run and allows ad requests.
 */
object AdsInitializer {
    @Volatile private var initialized = false

    fun canRequestAds(context: Context): Boolean =
        UserMessagingPlatform.getConsentInformation(context).canRequestAds()

    fun isPrivacyOptionsRequired(context: Context): Boolean =
        UserMessagingPlatform.getConsentInformation(context).privacyOptionsRequirementStatus ==
            ConsentInformation.PrivacyOptionsRequirementStatus.REQUIRED

    /** Called at app start: only initializes if consent from an earlier session allows it. */
    fun initialize(context: Context) {
        if (canRequestAds(context)) start(context)
    }

    /** Shows the consent form where required, then starts ads if allowed. */
    fun gatherConsent(activity: Activity, onDone: () -> Unit = {}) {
        val info = UserMessagingPlatform.getConsentInformation(activity)
        info.requestConsentInfoUpdate(
            activity,
            ConsentRequestParameters.Builder().build(),
            {
                UserMessagingPlatform.loadAndShowConsentFormIfRequired(activity) {
                    if (canRequestAds(activity)) start(activity)
                    onDone()
                }
            },
            {
                if (canRequestAds(activity)) start(activity)
                onDone()
            },
        )
    }

    fun showPrivacyOptions(activity: Activity) {
        UserMessagingPlatform.showPrivacyOptionsForm(activity) {}
    }

    private fun start(context: Context) {
        if (initialized) return
        initialized = true
        MobileAds.initialize(context.applicationContext) {}
    }
}
