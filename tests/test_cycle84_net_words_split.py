"""Cycle 84 (H5-55, remainder): the network words left app.js.

Cycle 81 measured the rede* dictionaries still sitting in STR in
site/app.js: ~77,595 raw bytes / ~21,363 gzipped that the public
page downloaded and parsed although it can never show a network
word (net.js itself only loads on the installed app's loopback
page). This cycle moves them:

* site/net.js defines NET_STR -- every rede* key except the
  public fallback below -- and merges it into STR as it loads,
  before initNetwork() at the end of the file renders any of them.
* site/app.js keeps exactly eight rede* keys, the ones its own
  public paths read without net.js: licenseWord/curatorName (the
  shelf's own cards call them) and the placeholder/sort words
  applyLang/renderNetSort touch on every page. net.js does not
  repeat them; the merge adds every other rede* key around them.
* Every other rede* reader in app.js sits behind netUi(), a live
  netPlay, or NET_LOCAL -- states only net.js can create -- and
  applyLang's data-i18n pass already skips non-string keys, so a
  public page without net.js must load, render and answer the
  audited public calls without throwing (proven below in Node,
  the cycle-81 way).
* NET_ERROR_KEYS already lived in net.js; the audit found no
  network error table left in app.js to move.

Oracle: the 1.6.61 STR (git HEAD when this cycle started). The
rede* key list is frozen below (310 per language), and every
value is pinned by type + length + sha256 (function values by
their source text), so the merged dictionary must equal the
baseline word for word, not just carry the same names.

Cycle 109 extension: cycle 108 added two legitimate keys for
the "only on this device" filter (redeHereOnly in app.js,
redeHereNone in net.js) without extending this baseline, and
the 1.6.67 CI run failed on exactly these three tests. The
baseline below now carries those two keys per language with
their cycle-108 values; a full diff against the pre-fix tree
showed no other key added, removed or changed.
"""

import gzip
import hashlib
import json
import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / "site"
APP = (SITE / "app.js").read_text(encoding="utf-8")
NET = (SITE / "net.js").read_text(encoding="utf-8")
SW = (SITE / "sw.js").read_text(encoding="utf-8")

FALLBACK_KEYS = ["redeAddLicenseOwn", "redeShelfName", "redeShelfLocal",
                 "redeCuratorFallback", "redeSearchPlaceholder",
                 "redeSortLabel", "redeSortAuthor", "redeSortRecent",
                 # Cycle 109: redeHereOnly joined the fallback set in
                 # cycle 108 -- app.js defines it and its own render
                 # path sets the filter chip's label from it.
                 "redeHereOnly"]

# key -> [kind, length, sha256[:16]] for pt and en, from 1.6.61.
EXPECTED = {
    "pt": {
        "redeAddAuthor": ["string",5,"07280b6aeabd2af7"],
        "redeAddBtn": ["string",27,"94336aa71a835cc9"],
        "redeAddCancel": ["string",14,"f51ecbdbd18a12c8"],
        "redeAddCancelledSaving": ["string",226,"a240cc5d28665e50"],
        "redeAddCancelledSending": ["string",192,"35af4b27ae224ecc"],
        "redeAddCancelling": ["string",19,"ebedf516bec3c837"],
        "redeAddCheckNote": ["string",252,"53b10cfd76a22c87"],
        "redeAddDone": ["string",113,"f2b4664420045dfe"],
        "redeAddDoneTranscript": ["string",214,"00ef80eedbcbaaab"],
        "redeAddDoneTranscriptSrt": ["string",206,"7fa5df22fdc664fa"],
        "redeAddFile": ["string",16,"23898da4dacbf75e"],
        "redeAddLicense": ["string",7,"70dfbb512f6861e5"],
        "redeAddLicenseOwn": ["string",34,"e38ffd176c8d584d"],
        "redeAddMissing": ["string",44,"2d6d55fb13f9a4a7"],
        "redeAddSaving": ["string",100,"0437ea16ab5cf2da"],
        "redeAddSendFail": ["string",67,"53552c32af91e735"],
        "redeAddSending": ["fn",65,"1ea141f0875216a3"],
        "redeAddSendingPlain": ["string",45,"436c12d1355eac45"],
        "redeAddSplit": ["string",216,"7eb73c20a00b93ad"],
        "redeAddSplitTranscript": ["string",75,"9a70478487a3b81b"],
        "redeAddSplitTranscriptNote": ["string",220,"67bcc4d025d7b594"],
        "redeAddText": ["string",136,"a42beecc05d26924"],
        "redeAddTitle": ["string",36,"bac965e9eb9baa36"],
        "redeAddTranscript": ["string",36,"3b739d90a404d92c"],
        "redeAddTranscriptInvalid": ["string",337,"ffcc338d623cbc6a"],
        "redeAddTranscriptLarge": ["string",198,"47f84fd3d0345446"],
        "redeAddTranscriptNote": ["string",515,"bdf339fafeb2c821"],
        "redeAddWorkTitle": ["string",6,"4c08a5d5feb22ce2"],
        "redeArrivedDays": ["fn",63,"a317a621a17551e2"],
        "redeArrivedToday": ["string",11,"49c1625b4488ef55"],
        "redeArrivedYesterday": ["string",12,"f6a9c2a5c995cb6d"],
        "redeAt": ["fn",16,"a6b152ea087aa76d"],
        "redeAvailable": ["string",18,"776fda18d5289cc8"],
        "redeBlock": ["string",8,"096dc9d4b0204272"],
        "redeBlockWork": ["string",13,"427ba8855e5cf7fc"],
        "redeBlockedDone": ["fn",91,"b97e99c25569cf02"],
        "redeBlockedNote": ["string",107,"95c550039b6cb573"],
        "redeBlockedWord": ["fn",62,"ba144950791535c2"],
        "redeBlockedWorks": ["string",16,"d839b820f67fcd20"],
        "redeBundleAlready": ["fn",213,"35c43214190dca75"],
        "redeBundleBtn": ["fn",54,"8c4a635e0b3fcbee"],
        "redeBundleCancel": ["string",19,"59f0e6ea2eae4a9b"],
        "redeBundleCancelledChecking": ["string",234,"c6b11be894f169eb"],
        "redeBundleCancelledSending": ["string",196,"afe2479abaa7f157"],
        "redeBundleCancelling": ["string",24,"78e4d7b607f0e27f"],
        "redeBundleChecking": ["string",125,"5064b1807777c7fd"],
        "redeBundleCompleted": ["fn",209,"87ad9245a0812a66"],
        "redeBundleDone": ["fn",436,"7cc537adf298e2f8"],
        "redeBundleErrBlocked": ["string",102,"4a76d28fffda687c"],
        "redeBundleErrBusy": ["string",64,"4f9036f4e080cf88"],
        "redeBundleErrChanged": ["string",170,"a1a6a96b7a64d8ed"],
        "redeBundleErrDisk": ["string",94,"1ec98aa57ca509db"],
        "redeBundleErrIncomplete": ["string",187,"71975379e7896475"],
        "redeBundleErrInvalid": ["string",154,"1d64348b4fee439a"],
        "redeBundleErrNeedsPreview": ["string",231,"f34db7376182cc39"],
        "redeBundleErrNoSpace": ["string",205,"869107ddcf382af0"],
        "redeBundleErrNotAudio": ["string",77,"3f39d7d8478b704a"],
        "redeBundleErrTooLarge": ["string",98,"5a9ecba6a4f160bf"],
        "redeBundleErrUnknown": ["string",33,"fd708248808861d7"],
        "redeBundleFile": ["string",24,"fd37c837ad1f8f06"],
        "redeBundleGone": ["string",131,"f0cb9d8e2d09c2f1"],
        "redeBundleGroup": ["string",28,"20a7f8b8a9cb2303"],
        "redeBundleImport": ["string",8,"e7f0e6d956c17ec8"],
        "redeBundleImported": ["fn",230,"b10e1ca3713a1ffc"],
        "redeBundleListen": ["string",11,"67d220f912f11ca7"],
        "redeBundleMaking": ["string",68,"1722672e2b9d686e"],
        "redeBundlePreviewCancel": ["string",8,"bb9dbb406dcbd524"],
        "redeBundlePreviewCancelled": ["string",49,"ea6b6f64dc446ae2"],
        "redeBundlePreviewLines": ["fn",1946,"97ae4b466b9b8eda"],
        "redeBundlePreviewOld": ["string",153,"4801c272fa52f732"],
        "redeBundlePreviewing": ["string",49,"50050d356e93e090"],
        "redeBundleSendFail": ["string",59,"0a790eb5b26aca38"],
        "redeBundleSending": ["fn",89,"d1943642c1f3bba1"],
        "redeBundleSendingPlain": ["fn",75,"9b40b948bd6515c2"],
        "redeBundleText": ["string",498,"c5bbaa2d2002cbf5"],
        "redeBundleTitle": ["string",36,"a53f50f345d3bba8"],
        "redeBundleTooLargeCard": ["fn",295,"23a29be2c6f5a0bb"],
        "redeCancelDownload": ["string",17,"cdd64d8d4333711f"],
        "redeCancelling": ["string",77,"ba631cae86ffcf81"],
        "redeChapter": ["fn",38,"64de50870ed128ab"],
        "redeChapterArrived": ["fn",92,"479f70b2a3fc851c"],
        "redeChapterTitles": ["fn",63,"b2049c25b8c4c420"],
        "redeChapterTranscript": ["string",21,"2cf424dc8ba3a5fa"],
        "redeChapterWaiting": ["fn",162,"0c9b1c312b7ecb8d"],
        "redeChaptersWord": ["fn",49,"e293568d08a3f0fd"],
        "redeClockAhead": ["string",329,"682bc82fe9f5f440"],
        "redeClockBehind": ["string",328,"148f2782dd641391"],
        "redeConnect": ["string",15,"38ac938958bcab80"],
        "redeConsent": ["string",134,"70f8337bf1e3b9bf"],
        "redeContinueDownload": ["string",9,"63e2bbaf1c924391"],
        "redeCuratedBy": ["fn",26,"0936a12c1e274640"],
        "redeCuratorBlockedDone": ["fn",86,"15b945e6c1cb452e"],
        "redeCuratorFallback": ["fn",29,"38f2aac5c341146b"],
        "redeCuratorKey": ["fn",21,"a15dca721b696665"],
        "redeCuratorUnblockedDone": ["fn",67,"7113b0eb08902dcd"],
        "redeCurators": ["string",9,"ef85f3d5e533d819"],
        "redeCuratorsWord": ["fn",48,"1fce5984b9075e1f"],
        "redeDeclaredDuration": ["string",102,"1d26677a8acd657c"],
        "redeDeclaredMismatch": ["string",98,"3a856ca7fcd63a60"],
        "redeDeclaredTranscript": ["fn",222,"d6def653b4e55e15"],
        "redeDetails": ["string",8,"62c95076dbeb3160"],
        "redeDetailsBusy": ["string",18,"21cf77cb544e1e41"],
        "redeDetailsErrBlocked": ["string",34,"fb71618903b9cb35"],
        "redeDetailsErrBusy": ["string",68,"9cdbab6f047942db"],
        "redeDetailsErrOff": ["string",82,"f08c00e7ce53a1e9"],
        "redeDetailsErrRefused": ["string",123,"49d5c148f6cef427"],
        "redeDetailsErrUnavailable": ["string",140,"941264433a7fcc29"],
        "redeDetailsMore": ["fn",65,"abe38c7a64b8adc6"],
        "redeDetailsSession": ["string",98,"35515b9065eec605"],
        "redeDirDone": ["fn",136,"a920339cf1157a09"],
        "redeDirExport": ["string",22,"37239350ed47a53b"],
        "redeDirLabel": ["string",20,"c8454b00bc8de92c"],
        "redeDirQueued": ["string",77,"f66262917dd4a506"],
        "redeDirTooLarge": ["fn",288,"22a3d3a787bea753"],
        "redeDisconnect": ["string",19,"491ce35e0115a245"],
        "redeDisk": ["fn",520,"1b05072c98b37af1"],
        "redeDismiss": ["string",12,"f39dd9babf20effb"],
        "redeDownloadAsked": ["string",50,"e9177eb52936befd"],
        "redeDownloadCancelled": ["fn",298,"4ce1a655239193a3"],
        "redeDownloadDeferred": ["fn",359,"cb85438d6859183e"],
        "redeDownloadErrAlready": ["string",45,"9e3901687484b655"],
        "redeDownloadErrBusy": ["string",183,"e0da3e896f6cf519"],
        "redeDownloadErrDisk": ["string",131,"024f38f432b0c241"],
        "redeDownloadErrFailed": ["string",94,"54d297fc010c9aff"],
        "redeDownloadErrNoSourceCatalog": ["string",211,"6662e7053127e70f"],
        "redeDownloadErrNoSourcePartial": ["string",130,"f2cdadeb525010f6"],
        "redeDownloadErrNoSpace": ["fn",278,"824ce37adfcf5655"],
        "redeDownloadHere": ["string",42,"0837fee6533967bb"],
        "redeDownloadWork": ["string",6,"b45ae836a031074e"],
        "redeDownloading": ["fn",218,"fe46485c19fedfa9"],
        "redeDuration": ["string",41,"3c073f4a18e10ee2"],
        "redeDurationApprox": ["string",53,"0a50ce5aafe82174"],
        "redeEmpty": ["string",157,"c2afeb53a51b78b4"],
        "redeEmptyNoPeers": ["string",303,"26613c0ff0202be2"],
        "redeEmptyNoWorks": ["string",171,"032d680439d37e0f"],
        "redeErrActionUnknown": ["string",18,"d0cebc7b794ddce4"],
        "redeErrAddNoSpace": ["string",206,"1fa3a1a9c39a26b3"],
        "redeErrAudioChangedReading": ["string",49,"b1517304e1cc4671"],
        "redeErrAudioChangedStoring": ["string",72,"dd35e98b3462d9dd"],
        "redeErrAudioEmpty": ["string",30,"0819648f00f49410"],
        "redeErrAudioNotAudio": ["string",156,"593f3e5db8bd2bcb"],
        "redeErrAudioSizeMismatch": ["string",70,"000b9caeb2578f72"],
        "redeErrCuratorInvalid": ["string",17,"9090c8278bc8cc55"],
        "redeErrDirectoryInvalid": ["string",30,"9b74df511409834f"],
        "redeErrDirectoryNotJson": ["string",47,"5b547213dae8945e"],
        "redeErrInvalidRequest": ["string",33,"c7d0cecaf9477328"],
        "redeErrManifestFields": ["string",144,"98b431305dbe022b"],
        "redeErrManifestNoSpace": ["string",147,"4976df4e61587f12"],
        "redeErrMissingFields": ["string",42,"d66d59ea0174cb6f"],
        "redeErrNetworkOffSync": ["string",64,"0b0a26550873815f"],
        "redeErrNodePortBusy": ["fn",134,"702ef5a91f09d773"],
        "redeErrPlayableNoSpace": ["string",155,"4d283842e8013642"],
        "redeErrReserveNoSpace": ["string",147,"4976df4e61587f12"],
        "redeErrTranscriptEmpty": ["string",142,"32ea3f9d41a89c7e"],
        "redeErrTranscriptMalformed": ["string",308,"54588f4c3f139427"],
        "redeErrTranscriptNoCues": ["string",164,"38475551fda3d7b8"],
        "redeErrTranscriptNotText": ["string",353,"fa548370a62ee15b"],
        "redeErrTranscriptTooLarge": ["string",198,"c0f933700167b953"],
        "redeErrUploadInterrupted": ["string",49,"c1b7b9eff1819d3a"],
        "redeErrUploadNoSpace": ["string",175,"7735f058ffad7e7b"],
        "redeErrUploadSize": ["string",49,"c7c7e3faccf96fb9"],
        "redeErrUploadTranscriptInterrupted": ["string",74,"5e6713e931704ff7"],
        "redeErrUploadTranscriptNoAudio": ["string",90,"88e3f7029bdedfd6"],
        "redeErrUploadTranscriptSize": ["string",92,"b8fd06c4d70a6a1b"],
        "redeErrUploadTranscriptTooLarge": ["string",110,"80263b2ae6a8c97a"],
        "redeErrWorkAskedHere": ["string",27,"2647dc0c43d98504"],
        "redeErrWorkInvalid": ["string",14,"9e898e2702b231a8"],
        "redeErrWorkNotComplete": ["string",40,"4fcc0868161c9cea"],
        "redeErrWorkRefusedHere": ["string",29,"2db4c8124a26e42b"],
        "redeErrWorkSizeMismatch": ["string",80,"baf03590a44735ba"],
        "redeErrWorkUnknown": ["string",33,"fd708248808861d7"],
        "redeEta": ["fn",50,"2817204e478f779c"],
        "redeExplain": ["string",558,"36f5bf7a71640ada"],
        "redeEyebrow": ["string",24,"9803a2d6e44b59e4"],
        "redeFollow": ["string",6,"87eae1d420a2eaaa"],
        "redeFollowed": ["string",27,"bacdb8b8fbc7db60"],
        "redeFollowedDone": ["fn",71,"18c07caf5386ac12"],
        "redeHereNone": ["string",138,"980653afaeb77b1d"],
        "redeHereOnly": ["string",17,"8f018730198f1ac0"],
        "redeIntentAt": ["fn",16,"a6b152ea087aa76d"],
        "redeIntentDate": ["fn",33,"6846ca17a89f9562"],
        "redeIntentHeld": ["fn",100,"7c26a08deec9197d"],
        "redeIntentNetworkOff": ["string",87,"164f864f5b078607"],
        "redeIntentNoSpace": ["string",159,"7c7c3f5b367270e9"],
        "redeIntentOn": ["fn",39,"402a9b053580bfa9"],
        "redeIntentPaused": ["string",79,"4b68fae6961bc923"],
        "redeIntentQueue": ["fn",169,"0dec4859c35ef2cb"],
        "redeIntentRetry": ["fn",149,"fbc4f5f2cc8f24cf"],
        "redeIntentSoon": ["string",5,"ab411d103d7b2cfb"],
        "redeIntentStopped": ["string",168,"08e6291e431b2e92"],
        "redeIntentWanted": ["string",67,"bdd1bb9a8c41d620"],
        "redeLimit": ["string",392,"2c284e65ea510f18"],
        "redeListen": ["string",5,"76a30e43448f8e33"],
        "redeListenArrived": ["fn",150,"913c47ee77d37ff9"],
        "redeListenGaveUp": ["string",128,"8f5ff2a8814c5ab9"],
        "redeListenWaiting": ["string",191,"9ef1c6f977e33305"],
        "redeLocal": ["string",14,"5271582de3d0a838"],
        "redeManualText": ["string",217,"bf46f1c6be88a212"],
        "redeManualTitle": ["string",28,"448a627410d3f5d9"],
        "redeNew": ["string",40,"eb7890095c67ba0c"],
        "redeNewNote": ["string",157,"71cca57a4e1f792d"],
        "redeOff": ["string",58,"3beb64fcd9558f8d"],
        "redeOn": ["fn",245,"6ad0e2cf67839d39"],
        "redeOnDateAt": ["fn",32,"87991536704cb69d"],
        "redeOwn": ["string",19,"8e5f24e6bbe3d62e"],
        "redePart": ["fn",35,"274d02f2e48e07c0"],
        "redePartialHeld": ["fn",213,"71254d5c2d2ee786"],
        "redePartsWord": ["fn",43,"7c8afc44d3021364"],
        "redePauseDownload": ["string",6,"cd25ee5b1db8f5b0"],
        "redePeerBtn": ["string",13,"70b86c5cf28607a7"],
        "redePeerDone": ["string",110,"226a5759a1281c00"],
        "redePeerLabel": ["string",18,"2fcaf9d7743c885c"],
        "redePin": ["string",24,"de592d48f816b149"],
        "redePinned": ["string",81,"a1457f15a956de76"],
        "redePlayableNow": ["fn",225,"5da2dbb6c4020096"],
        "redePlayableNowParts": ["fn",219,"13cc4c08db687f8c"],
        "redePointBtn": ["string",27,"4a7d81b0d170bc6e"],
        "redePointDone": ["string",124,"10b772dd327a1495"],
        "redePointLabel": ["string",42,"d2291daeb7289357"],
        "redeRange": ["fn",23,"d841e2a04ad5cdcc"],
        "redeRangesMore": ["fn",20,"50bed29003a3b745"],
        "redeRemove": ["string",22,"659f51a8e05a5c03"],
        "redeRemoveLocalConfirm": ["fn",200,"2b78d8bbeef62073"],
        "redeRemoveOwnConfirm": ["fn",120,"a382941080469de4"],
        "redeRemovePartialConfirm": ["fn",228,"48709eb992ea3ba1"],
        "redeRemoved": ["fn",103,"df16aa6614d909c1"],
        "redeRemovedLocal": ["fn",145,"bf04898eaf295773"],
        "redeRemovedOwn": ["fn",78,"525f1a8459786092"],
        "redeResumeChapter": ["fn",38,"7b894f10da6f6778"],
        "redeResumeDownload": ["string",20,"a31f0c2ff44150f4"],
        "redeResumePart": ["fn",35,"9b369bad92319391"],
        "redeSearchFound": ["fn",48,"8b5ae5d79736aa6a"],
        "redeSearchLabel": ["string",14,"2226ed41d50ba092"],
        "redeSearchNone": ["string",65,"2241321acbe68f25"],
        "redeSearchPlaceholder": ["string",40,"42d03ab7758b0b41"],
        "redeSeeding": ["string",46,"d84e223bc540c1fe"],
        "redeShelfBtn": ["string",11,"79b680c319cc0a00"],
        "redeShelfCleared": ["string",165,"6ecc1955f989360e"],
        "redeShelfDone": ["fn",256,"b0c80c3f2e9e0b21"],
        "redeShelfErrDisk": ["string",112,"83e6def07cd060ec"],
        "redeShelfErrGenerated": ["string",192,"dc02fb31c237501e"],
        "redeShelfErrInvisible": ["string",175,"97b4797e477f35ea"],
        "redeShelfErrNotText": ["string",59,"e15a8a8ee81e7d70"],
        "redeShelfErrTooLong": ["fn",135,"9ecc97b208f32794"],
        "redeShelfLabel": ["string",34,"608e3cdbab04bbb2"],
        "redeShelfLocal": ["string",20,"426ddfc4da1bb74a"],
        "redeShelfName": ["fn",30,"82906546127f89a4"],
        "redeShelfNote": ["string",380,"4b3db283a0b2a782"],
        "redeShelfText": ["string",133,"9ab17d4481114253"],
        "redeShelfTitle": ["string",24,"284a1959728db86d"],
        "redeShowMore": ["fn",87,"4ac73cc4bb053a78"],
        "redeShowMoreBlocked": ["fn",98,"e461e1c76f63b58b"],
        "redeShowMoreCurators": ["fn",91,"803dd39916d7c665"],
        "redeShowMoreWaiting": ["fn",99,"0d2938ad62bfc742"],
        "redeSortAuthor": ["string",9,"325ea584bf83892b"],
        "redeSortLabel": ["string",15,"5324c7656a733616"],
        "redeSortRecent": ["string",19,"00ebe2b94f373bda"],
        "redeSourceWaiting": ["fn",331,"bb8b2ac02a85076a"],
        "redeSplitDone": ["fn",100,"b5fd7660b2ea07ca"],
        "redeSplitTooShort": ["string",58,"8d4df63814599820"],
        "redeSplitTranscriptDone": ["fn",128,"f3ce4c824adee1d4"],
        "redeSplitUnsafe": ["string",64,"a0dd658721c109f1"],
        "redeSplitUnsupported": ["string",129,"91f07940e6a4a972"],
        "redeStale": ["string",115,"4e5be5d921c6f596"],
        "redeStateOff": ["string",14,"5ad3c4f6044b4982"],
        "redeStateOn": ["string",14,"37cf4c22dc88b6dd"],
        "redeStopWaiting": ["string",16,"c8a84aa8fa26edb9"],
        "redeSyncLast": ["fn",43,"df6009a3e6e79459"],
        "redeSyncNever": ["string",39,"5325928aa5cad333"],
        "redeSyncNone": ["fn",72,"79cf0a2f713f2be7"],
        "redeSyncNow": ["string",17,"748a1a584b997c4e"],
        "redeSyncPolBtn": ["string",15,"46f4d24b9641bd54"],
        "redeSyncPolDone": ["string",175,"b21ec997156de7f4"],
        "redeSyncPolErrDisk": ["string",120,"0ecbf07326ebb86a"],
        "redeSyncPolErrInvalid": ["string",126,"237e45a6bc414947"],
        "redeSyncPolErrLanguage": ["string",125,"4c1ae508b4b233aa"],
        "redeSyncPolErrLimit": ["string",108,"e121fff8431e42ba"],
        "redeSyncPolErrNotObject": ["string",62,"f5037dd6256040fa"],
        "redeSyncPolErrOrder": ["string",87,"152edfebe82a840a"],
        "redeSyncPolLangLabel": ["string",54,"056d3bb39bcdfd59"],
        "redeSyncPolMaxTotalLabel": ["string",60,"6783ba4577670d07"],
        "redeSyncPolMaxWorkLabel": ["string",49,"52885cd4260dca2a"],
        "redeSyncPolOrderFewest": ["string",24,"50cc8bec107e4510"],
        "redeSyncPolOrderId": ["string",19,"d810f23b29b6cd95"],
        "redeSyncPolOrderLabel": ["string",15,"83cba687eb388e97"],
        "redeSyncPolOrderSmallest": ["string",14,"4ca1670f62ef0f66"],
        "redeSyncPolText": ["string",154,"543de3268cead8d3"],
        "redeSyncPolTitle": ["string",20,"37d0636f91f05369"],
        "redeSyncing": ["string",14,"4f8bad1b8ff0f376"],
        "redeSyncingNote": ["string",93,"8295fb7c1f7ee8fd"],
        "redeTitle": ["string",38,"b64307d50f512218"],
        "redeTrustBlocked": ["string",9,"1cef461b67c85ed2"],
        "redeTrustFollowed": ["string",7,"1fc9374e6674c7ac"],
        "redeTrustNew": ["string",4,"332a35baaefc4411"],
        "redeTrustOwn": ["string",4,"9548a53a0c2558f1"],
        "redeUnavailable": ["string",271,"0e8a0d51f14f7abd"],
        "redeUnblock": ["string",11,"d4c2d75416f69c74"],
        "redeUnblockedDone": ["fn",58,"5a6d50241023e71d"],
        "redeUnfollow": ["string",16,"70ccb9a0e3eac8f6"],
        "redeUnfollowedDone": ["fn",87,"13367ebf1a99142d"],
        "redeUnpin": ["string",8,"4f3251de5ceac24e"],
        "redeUnpinned": ["string",78,"1144ef0c31784bdb"],
        "redeWaiting": ["string",22,"ffe62a172c0ac166"],
        "redeWaitingCuratorBlocked": ["string",151,"b34cc661cc6f818a"],
        "redeWaitingNotInCatalogs": ["string",230,"40da3cb32ebe4324"],
        "redeWaitingSavedName": ["string",47,"1ea6f3775cdf6b43"],
        "redeWaitingUnblockCurator": ["string",21,"49642ffc7d9cf66c"],
        "redeWaitingUnknown": ["string",97,"6651497c25db632e"],
        "redeWaitingWord": ["fn",65,"d386c2fa4133bcdf"],
        "redeWithTranscript": ["string",15,"2d0a6bef45499c5e"],
        "redeWorksWord": ["fn",41,"2edcfd446e00a829"],
        "redeYesterdayAt": ["fn",22,"fa5134159300fdb3"]
    },
    "en": {
        "redeAddAuthor": ["string",6,"d95082a2ee57f3e4"],
        "redeAddBtn": ["string",18,"e1c394217c650f54"],
        "redeAddCancel": ["string",13,"326d9c957d5a6cd9"],
        "redeAddCancelledSaving": ["string",205,"8e29ac068d4d4016"],
        "redeAddCancelledSending": ["string",188,"1db5b2a5b7cb450a"],
        "redeAddCancelling": ["string",21,"9d4360b861bde6ee"],
        "redeAddCheckNote": ["string",268,"3796484b37ad8f1e"],
        "redeAddDone": ["string",93,"e7c3cb4527b8b029"],
        "redeAddDoneTranscript": ["string",194,"151d19770d7cc65d"],
        "redeAddDoneTranscriptSrt": ["string",209,"a3c750f78fb7f932"],
        "redeAddFile": ["string",10,"f1d0cb3e48fc404b"],
        "redeAddLicense": ["string",7,"c011d6097bfbc8e9"],
        "redeAddLicenseOwn": ["string",26,"3b2f47faca263f66"],
        "redeAddMissing": ["string",45,"9d1bb18e1c3888a2"],
        "redeAddSaving": ["string",88,"1b3b0256ca5b00a4"],
        "redeAddSendFail": ["string",59,"ca3645364ff120b8"],
        "redeAddSending": ["fn",59,"cd363242d161112d"],
        "redeAddSendingPlain": ["string",39,"07aeda1787d00485"],
        "redeAddSplit": ["string",215,"325d416fe364d313"],
        "redeAddSplitTranscript": ["string",66,"6d7de51e8117c698"],
        "redeAddSplitTranscriptNote": ["string",203,"5227d604dafcdee8"],
        "redeAddText": ["string",124,"582102febb8605d3"],
        "redeAddTitle": ["string",21,"ab7c28b9d1a7aa16"],
        "redeAddTranscript": ["string",35,"094650a34a6b5d6b"],
        "redeAddTranscriptInvalid": ["string",322,"19499ed409d975bb"],
        "redeAddTranscriptLarge": ["string",196,"13ba72825383f51e"],
        "redeAddTranscriptNote": ["string",509,"daf9d329b704d193"],
        "redeAddWorkTitle": ["string",5,"7e8cd2056da73a7f"],
        "redeArrivedDays": ["fn",67,"5cd894d3786ca6aa"],
        "redeArrivedToday": ["string",13,"658f3a9c49038db5"],
        "redeArrivedYesterday": ["string",17,"2a90fefdafd7c402"],
        "redeAt": ["fn",16,"10a883f49b23c38a"],
        "redeAvailable": ["string",24,"e88c18031c2e7446"],
        "redeBlock": ["string",5,"211d0bb8cf4f5b52"],
        "redeBlockWork": ["string",10,"d8217cba17a6b552"],
        "redeBlockedDone": ["fn",84,"1884f5d7b8ae4c6b"],
        "redeBlockedNote": ["string",101,"70e8e3684df8b983"],
        "redeBlockedWord": ["fn",57,"dc4e85e5b0c72c6b"],
        "redeBlockedWorks": ["string",13,"ca496819693804a0"],
        "redeBundleAlready": ["fn",224,"72f931b97e2663ae"],
        "redeBundleBtn": ["fn",53,"5a7e758c4f836d77"],
        "redeBundleCancel": ["string",13,"6dd6cafb0d3f5ef8"],
        "redeBundleCancelledChecking": ["string",230,"d234634c95c684c6"],
        "redeBundleCancelledSending": ["string",209,"72a9711632ef11f8"],
        "redeBundleCancelling": ["string",21,"a031cb16de5123bc"],
        "redeBundleChecking": ["string",131,"d49fe10a98fe72ca"],
        "redeBundleCompleted": ["fn",218,"3f63f0dee9a787d9"],
        "redeBundleDone": ["fn",454,"dee69008b9ee9a66"],
        "redeBundleErrBlocked": ["string",91,"4c574c380cff449f"],
        "redeBundleErrBusy": ["string",72,"c31d8edce85a2b15"],
        "redeBundleErrChanged": ["string",165,"a8cb64d2ca576ef3"],
        "redeBundleErrDisk": ["string",84,"c7dc59cb09dd0993"],
        "redeBundleErrIncomplete": ["string",194,"793763d7d8577c5a"],
        "redeBundleErrInvalid": ["string",138,"75b7af69eb753fe5"],
        "redeBundleErrNeedsPreview": ["string",232,"00a3fff4c7e5aebc"],
        "redeBundleErrNoSpace": ["string",207,"a3d2ef3b4d9e2a95"],
        "redeBundleErrNotAudio": ["string",82,"0aa9f86adf47d8f2"],
        "redeBundleErrTooLarge": ["string",94,"33a172da657c7944"],
        "redeBundleErrUnknown": ["string",28,"bc8de8a342080c84"],
        "redeBundleFile": ["string",18,"7fad2926b66cf2a2"],
        "redeBundleGone": ["string",128,"6c22f2302f0e83e6"],
        "redeBundleGroup": ["string",25,"f5079d31a5776383"],
        "redeBundleImport": ["string",6,"2cff9baabf56ca00"],
        "redeBundleImported": ["fn",238,"7322326aed0a36c8"],
        "redeBundleListen": ["string",10,"f84204666446bcad"],
        "redeBundleMaking": ["string",68,"7513ab912d9a1d1d"],
        "redeBundlePreviewCancel": ["string",6,"19766ed6ccb2f4a3"],
        "redeBundlePreviewCancelled": ["string",48,"2987dbf0d2b32d4a"],
        "redeBundlePreviewLines": ["fn",1955,"d51a2976732682e7"],
        "redeBundlePreviewOld": ["string",136,"ecc54fd05862d1a5"],
        "redeBundlePreviewing": ["string",51,"c04d4ce2fc3a43cf"],
        "redeBundleSendFail": ["string",57,"2814c7c653878611"],
        "redeBundleSending": ["fn",86,"50ca5b2d0a0c9193"],
        "redeBundleSendingPlain": ["fn",72,"bab2cc924b575bdb"],
        "redeBundleText": ["string",506,"0011406fe52b4002"],
        "redeBundleTitle": ["string",35,"5f06efac36579aa9"],
        "redeBundleTooLargeCard": ["fn",295,"61cdf12df3d0a12a"],
        "redeCancelDownload": ["string",15,"de5b23e69cd1763b"],
        "redeCancelling": ["string",77,"c2d9bcbd18559070"],
        "redeChapter": ["fn",37,"458d5ba4c6534c97"],
        "redeChapterArrived": ["fn",90,"dcaafb7f9833443e"],
        "redeChapterTitles": ["fn",61,"a10285382ee01b59"],
        "redeChapterTranscript": ["string",19,"85628896086eb17a"],
        "redeChapterWaiting": ["fn",156,"aeb9ab8790524620"],
        "redeChaptersWord": ["fn",47,"0476bf485a440e30"],
        "redeClockAhead": ["string",306,"3b00754305a50a6a"],
        "redeClockBehind": ["string",307,"a391a36fdc37d207"],
        "redeConnect": ["string",22,"8e5eb51a8f9b5dbe"],
        "redeConsent": ["string",129,"cbf3c11dd4ff644a"],
        "redeContinueDownload": ["string",8,"31fbef162594de01"],
        "redeCuratedBy": ["fn",24,"07394a94826df8c3"],
        "redeCuratorBlockedDone": ["fn",74,"9494257069469119"],
        "redeCuratorFallback": ["fn",29,"4ad8608096e14fc8"],
        "redeCuratorKey": ["fn",19,"2077702cbd60b1ea"],
        "redeCuratorUnblockedDone": ["fn",68,"b6a3cd1649f14845"],
        "redeCurators": ["string",8,"49b155720601a6a9"],
        "redeCuratorsWord": ["fn",47,"f79cf8be2ab29de5"],
        "redeDeclaredDuration": ["string",101,"cd1e48ccb3dbfd13"],
        "redeDeclaredMismatch": ["string",90,"ecd644329379c8d8"],
        "redeDeclaredTranscript": ["fn",218,"d0338017dcf59ed6"],
        "redeDetails": ["string",7,"45989de49fb7f66d"],
        "redeDetailsBusy": ["string",17,"dfefd995c5ba1047"],
        "redeDetailsErrBlocked": ["string",27,"99b8e06f69df65fa"],
        "redeDetailsErrBusy": ["string",61,"a04dfd887044ff78"],
        "redeDetailsErrOff": ["string",84,"e7213079659d7ce4"],
        "redeDetailsErrRefused": ["string",103,"2dd9bc4e5c86dc1c"],
        "redeDetailsErrUnavailable": ["string",132,"769d33dda7c1b419"],
        "redeDetailsMore": ["fn",70,"c5b6c7472cda2478"],
        "redeDetailsSession": ["string",103,"34cb5afb704dfdef"],
        "redeDirDone": ["fn",143,"33ea5dab0a4a8581"],
        "redeDirExport": ["string",19,"a980b9962788ae1c"],
        "redeDirLabel": ["string",14,"6bd38ae99e96a7be"],
        "redeDirQueued": ["string",74,"9b84c035ff02c48d"],
        "redeDirTooLarge": ["fn",268,"7d834b07fcbf6d18"],
        "redeDisconnect": ["string",27,"730f0c827531ba81"],
        "redeDisk": ["fn",496,"86787986973129de"],
        "redeDismiss": ["string",7,"48845bff334a50a5"],
        "redeDownloadAsked": ["string",52,"012ccebae80d15dc"],
        "redeDownloadCancelled": ["fn",298,"f34abbe83c4be35c"],
        "redeDownloadDeferred": ["fn",352,"dc4ba8fa242f93bb"],
        "redeDownloadErrAlready": ["string",56,"4fbf16d4b065b593"],
        "redeDownloadErrBusy": ["string",181,"6ef39fee10564ff1"],
        "redeDownloadErrDisk": ["string",133,"e86c52637bae97a8"],
        "redeDownloadErrFailed": ["string",96,"aca8fe24e46586aa"],
        "redeDownloadErrNoSourceCatalog": ["string",198,"6de59fd643b47443"],
        "redeDownloadErrNoSourcePartial": ["string",134,"2bd83c5e1c48857f"],
        "redeDownloadErrNoSpace": ["fn",287,"f149bbcbf52c3ff7"],
        "redeDownloadHere": ["string",38,"c4d4664be042ff33"],
        "redeDownloadWork": ["string",8,"d6eafe8235910042"],
        "redeDownloading": ["fn",211,"e6aa74f6891ac933"],
        "redeDuration": ["string",46,"18cc381b773cb869"],
        "redeDurationApprox": ["string",59,"0b9d89f5f859f005"],
        "redeEmpty": ["string",139,"d30269a329ed76d8"],
        "redeEmptyNoPeers": ["string",293,"e3dae55ec3bac1da"],
        "redeEmptyNoWorks": ["string",167,"22cba10b87319d3a"],
        "redeErrActionUnknown": ["string",15,"6fe9679f6dfe33fe"],
        "redeErrAddNoSpace": ["string",209,"62da381fb57959a1"],
        "redeErrAudioChangedReading": ["string",52,"186eaccb31d5d537"],
        "redeErrAudioChangedStoring": ["string",72,"7f66c2bca7e7c458"],
        "redeErrAudioEmpty": ["string",24,"fe4484c14b0b233d"],
        "redeErrAudioNotAudio": ["string",150,"dae359623a22f0fd"],
        "redeErrAudioSizeMismatch": ["string",71,"80efa61e3606f97e"],
        "redeErrCuratorInvalid": ["string",16,"2f2bfd63fff89abc"],
        "redeErrDirectoryInvalid": ["string",23,"84c6f81481213a10"],
        "redeErrDirectoryNotJson": ["string",38,"ee7f991a6607eaac"],
        "redeErrInvalidRequest": ["string",37,"bf2d4b4d2353e64d"],
        "redeErrManifestFields": ["string",139,"ddb624420f462094"],
        "redeErrManifestNoSpace": ["string",144,"d1e7fe2bba15e7f8"],
        "redeErrMissingFields": ["string",46,"c0afba660b8d4158"],
        "redeErrNetworkOffSync": ["string",61,"5e7a5253490afe82"],
        "redeErrNodePortBusy": ["fn",132,"3139592c2c3b7399"],
        "redeErrPlayableNoSpace": ["string",158,"6a982e3a4d2300c7"],
        "redeErrReserveNoSpace": ["string",144,"d1e7fe2bba15e7f8"],
        "redeErrTranscriptEmpty": ["string",131,"33110d6b4fb44952"],
        "redeErrTranscriptMalformed": ["string",304,"caa201388ab11bc6"],
        "redeErrTranscriptNoCues": ["string",147,"5cd3c872b079211e"],
        "redeErrTranscriptNotText": ["string",325,"8254f4c6e15ac0ee"],
        "redeErrTranscriptTooLarge": ["string",188,"3269b858fac1dfd3"],
        "redeErrUploadInterrupted": ["string",44,"477b6a33406440f7"],
        "redeErrUploadNoSpace": ["string",171,"0783f52a842c2997"],
        "redeErrUploadSize": ["string",40,"d79c9800ba6c0d2d"],
        "redeErrUploadTranscriptInterrupted": ["string",68,"7b49c2f15f662673"],
        "redeErrUploadTranscriptNoAudio": ["string",84,"f6058ce5f02c18b9"],
        "redeErrUploadTranscriptSize": ["string",81,"3a7a77da174f5f3d"],
        "redeErrUploadTranscriptTooLarge": ["string",107,"8fdee47588f0aff7"],
        "redeErrWorkAskedHere": ["string",38,"ecc8c93dbc315bc4"],
        "redeErrWorkInvalid": ["string",13,"028f6bc6baa8f47d"],
        "redeErrWorkNotComplete": ["string",43,"58bca6951bc94978"],
        "redeErrWorkRefusedHere": ["string",28,"59d023f2e718743e"],
        "redeErrWorkSizeMismatch": ["string",69,"c97d163ff295bb5e"],
        "redeErrWorkUnknown": ["string",28,"182453342fc2acdd"],
        "redeEta": ["fn",53,"3a6e505ac2b0ef45"],
        "redeExplain": ["string",536,"df59b28a3f47fa73"],
        "redeEyebrow": ["string",21,"81f76aec9e06017d"],
        "redeFollow": ["string",6,"641d1ef657bdfd9f"],
        "redeFollowed": ["string",24,"4d3bc59298a5c7c4"],
        "redeFollowedDone": ["fn",68,"8a8838314853600e"],
        "redeHereNone": ["string",146,"523fdd43b4ab415a"],
        "redeHereOnly": ["string",19,"040f8f2e203d42ce"],
        "redeIntentAt": ["fn",16,"10a883f49b23c38a"],
        "redeIntentDate": ["fn",33,"ad610364d93ecba6"],
        "redeIntentHeld": ["fn",105,"c9907b25cde7a369"],
        "redeIntentNetworkOff": ["string",105,"a6064f2a5796b266"],
        "redeIntentNoSpace": ["string",169,"e7efc85540f175cb"],
        "redeIntentOn": ["fn",39,"91d6522070586c00"],
        "redeIntentPaused": ["string",87,"120470125fbec35a"],
        "redeIntentQueue": ["fn",189,"c59b786aa1d80ee0"],
        "redeIntentRetry": ["fn",162,"4c014f116c0920a6"],
        "redeIntentSoon": ["string",7,"eed2d3e17776016d"],
        "redeIntentStopped": ["string",163,"8f5fa516c837fdbe"],
        "redeIntentWanted": ["string",65,"13ca264b5f7a7ec6"],
        "redeLimit": ["string",382,"23ee61961aed45c5"],
        "redeListen": ["string",6,"225d29f6201e1a63"],
        "redeListenArrived": ["fn",156,"c422f6b731de9f71"],
        "redeListenGaveUp": ["string",128,"fe84c4d00a1d2769"],
        "redeListenWaiting": ["string",206,"9c0e5602c839ae1f"],
        "redeLocal": ["string",14,"9b489748db553664"],
        "redeManualText": ["string",198,"a18fbb8b5db60e00"],
        "redeManualTitle": ["string",21,"a06449260a400875"],
        "redeNew": ["string",43,"6e848077850f94be"],
        "redeNewNote": ["string",142,"ee6d41ff26e35a32"],
        "redeOff": ["string",53,"b16f1ac0443b4e03"],
        "redeOn": ["fn",225,"ecb6eda301b11ecd"],
        "redeOnDateAt": ["fn",32,"7869acdd229acd98"],
        "redeOwn": ["string",11,"23950e084a8fcf9f"],
        "redePart": ["fn",34,"e91034f4696b9e15"],
        "redePartialHeld": ["fn",220,"f0fa982ae6a02b53"],
        "redePartsWord": ["fn",41,"6ff6189077658832"],
        "redePauseDownload": ["string",5,"858e4ba7a29fd38b"],
        "redePeerBtn": ["string",8,"d5860ed6e00abb27"],
        "redePeerDone": ["string",100,"09c72751cd93f2fb"],
        "redePeerLabel": ["string",12,"5c7363b8cea5ca65"],
        "redePin": ["string",20,"c93471f88383ef49"],
        "redePinned": ["string",85,"7ef289cec0e83437"],
        "redePlayableNow": ["fn",223,"7d9eb2148957e944"],
        "redePlayableNowParts": ["fn",217,"a64e0702568a17cf"],
        "redePointBtn": ["string",17,"230b70fdc9f3ffb5"],
        "redePointDone": ["string",109,"cfd1987ffed51779"],
        "redePointLabel": ["string",37,"9640575282ee45ae"],
        "redeRange": ["fn",24,"5b4aa386b44b5b26"],
        "redeRangesMore": ["fn",27,"1987ab396cb0b36a"],
        "redeRemove": ["string",23,"43b9a522b0eb267d"],
        "redeRemoveLocalConfirm": ["fn",194,"7e96c26273492537"],
        "redeRemoveOwnConfirm": ["fn",127,"db171af8f7b1df66"],
        "redeRemovePartialConfirm": ["fn",241,"4bd9fadcce73d20f"],
        "redeRemoved": ["fn",94,"cebdf5a93beedf80"],
        "redeRemovedLocal": ["fn",132,"31e937121769ad40"],
        "redeRemovedOwn": ["fn",79,"0bc4a7674f45e324"],
        "redeResumeChapter": ["fn",37,"a074058f00ea3942"],
        "redeResumeDownload": ["string",21,"27a2e41d7ec8fa83"],
        "redeResumePart": ["fn",34,"0ab24751d6489df4"],
        "redeSearchFound": ["fn",51,"e96f9961a42a1b12"],
        "redeSearchLabel": ["string",18,"a75c21627eb3ae53"],
        "redeSearchNone": ["string",77,"2b57ff125f82ae59"],
        "redeSearchPlaceholder": ["string",33,"55086babf44f5851"],
        "redeSeeding": ["string",38,"2d4cc6f4b280bf08"],
        "redeShelfBtn": ["string",9,"b7297226fd1f4681"],
        "redeShelfCleared": ["string",164,"7dd3bef071681eaf"],
        "redeShelfDone": ["fn",241,"59330c4e7f58f751"],
        "redeShelfErrDisk": ["string",104,"997549077b6c58ca"],
        "redeShelfErrGenerated": ["string",184,"f10007f4f1fa5da0"],
        "redeShelfErrInvisible": ["string",171,"3e5d28cbe4e9b309"],
        "redeShelfErrNotText": ["string",53,"65cca342b983b8a3"],
        "redeShelfErrTooLong": ["fn",127,"21f85f3489883509"],
        "redeShelfLabel": ["string",36,"97e5903cb970c4a5"],
        "redeShelfLocal": ["string",15,"9d05cd93c14c4989"],
        "redeShelfName": ["fn",25,"511f6562075abf8a"],
        "redeShelfNote": ["string",375,"f7189cc07f047aea"],
        "redeShelfText": ["string",106,"616097217db4cd62"],
        "redeShelfTitle": ["string",15,"3f029c4012ac589c"],
        "redeShowMore": ["fn",83,"94f2642539f447c5"],
        "redeShowMoreBlocked": ["fn",91,"cb5215ce0bad88dd"],
        "redeShowMoreCurators": ["fn",86,"cbdc58dd7034ae9f"],
        "redeShowMoreWaiting": ["fn",90,"3638825f67f15de7"],
        "redeSortAuthor": ["string",9,"e1db9fcafd8e7d3d"],
        "redeSortLabel": ["string",18,"08325b0f46cf80d4"],
        "redeSortRecent": ["string",17,"0b629e13d534472c"],
        "redeSourceWaiting": ["fn",343,"58e3a76fe057bf60"],
        "redeSplitDone": ["fn",106,"b66f8c6ab38f6f27"],
        "redeSplitTooShort": ["string",63,"118fd5ac9e0d6c13"],
        "redeSplitTranscriptDone": ["fn",125,"0350db532583d0b2"],
        "redeSplitUnsafe": ["string",54,"39492b725e81fdd0"],
        "redeSplitUnsupported": ["string",139,"c6e33a32ffd70713"],
        "redeStale": ["string",103,"840877aa2a1aca20"],
        "redeStateOff": ["string",11,"561c21035a12185d"],
        "redeStateOn": ["string",17,"579d3f461e0970e6"],
        "redeStopWaiting": ["string",12,"d4af24be40496439"],
        "redeSyncLast": ["fn",32,"5bc1d44286adbafb"],
        "redeSyncNever": ["string",36,"643c3cc232993866"],
        "redeSyncNone": ["fn",62,"d3fd3fe718425edd"],
        "redeSyncNow": ["string",8,"885e8f48bd70af10"],
        "redeSyncPolBtn": ["string",11,"57ee14ce1425ca9b"],
        "redeSyncPolDone": ["string",159,"45a435e3b28aa64d"],
        "redeSyncPolErrDisk": ["string",108,"96db4396ef0fc0b7"],
        "redeSyncPolErrInvalid": ["string",124,"1a0608a8ae65f937"],
        "redeSyncPolErrLanguage": ["string",121,"a040a32099822b8d"],
        "redeSyncPolErrLimit": ["string",109,"3972b99536f6bd78"],
        "redeSyncPolErrNotObject": ["string",61,"da2a4448fbab0ee9"],
        "redeSyncPolErrOrder": ["string",98,"d77d6f9056309aa7"],
        "redeSyncPolLangLabel": ["string",49,"ceac59c5acf3148a"],
        "redeSyncPolMaxTotalLabel": ["string",50,"fec23b392f9ad29a"],
        "redeSyncPolMaxWorkLabel": ["string",38,"999415ca2af2cef8"],
        "redeSyncPolOrderFewest": ["string",21,"e6a2941ea1b0f57c"],
        "redeSyncPolOrderId": ["string",18,"a9f2c794dd3e0abb"],
        "redeSyncPolOrderLabel": ["string",14,"5cbd31a29d80c917"],
        "redeSyncPolOrderSmallest": ["string",14,"4b15d87c3abcade2"],
        "redeSyncPolText": ["string",155,"1195ed3f02a1f7b2"],
        "redeSyncPolTitle": ["string",24,"d5e88693625ccd1b"],
        "redeSyncing": ["string",8,"8a046cc90ab0a981"],
        "redeSyncingNote": ["string",99,"5a39da1e1fc64bf3"],
        "redeTitle": ["string",37,"a8e6270b9e6be5a4"],
        "redeTrustBlocked": ["string",7,"6973dddd3ef9cb6a"],
        "redeTrustFollowed": ["string",8,"17b669561c95d3ac"],
        "redeTrustNew": ["string",3,"11507a0e2f5e69d5"],
        "redeTrustOwn": ["string",3,"bb0347a468d97e98"],
        "redeUnavailable": ["string",265,"1c129933ac983cf4"],
        "redeUnblock": ["string",7,"712da63171e0c9de"],
        "redeUnblockedDone": ["fn",62,"883b955a9e7d23fe"],
        "redeUnfollow": ["string",8,"778d568e88192d0f"],
        "redeUnfollowedDone": ["fn",86,"511a95425c7d336b"],
        "redeUnpin": ["string",5,"ee3c716130546a45"],
        "redeUnpinned": ["string",73,"3d0e0ed21d2fa6fa"],
        "redeWaiting": ["string",17,"d0d562192b097937"],
        "redeWaitingCuratorBlocked": ["string",149,"aa39a0595cc1f44f"],
        "redeWaitingNotInCatalogs": ["string",213,"ae29f128ae5736bb"],
        "redeWaitingSavedName": ["string",42,"74272b1e8b1bf5d2"],
        "redeWaitingUnblockCurator": ["string",19,"9edf3f8ae399b1ec"],
        "redeWaitingUnknown": ["string",92,"05fb1b81b98af7aa"],
        "redeWaitingWord": ["fn",55,"dbe487fd2adf7d37"],
        "redeWithTranscript": ["string",15,"9658eb2d221d08cd"],
        "redeWorksWord": ["fn",41,"e4a1755c4c004324"],
        "redeYesterdayAt": ["fn",26,"2da356f23f4740ca"]
    }
}
REDE_KEYS_1661 = sorted(EXPECTED["pt"])
MOVED_KEYS = [k for k in REDE_KEYS_1661 if k not in FALLBACK_KEYS]

EXTRACT = r"""
const fs = require("fs");
function extractObj(src, marker) {
  const s = src.indexOf(marker);
  const open = src.indexOf("{", s);
  let depth = 0, i = open, state = null;
  for (; i < src.length; i++) {
    const c = src[i];
    if (state) {
      if (c === "\\") i++;
      else if (c === state) state = null;
      continue;
    }
    if (c === '"' || c === "'") state = c;
    else if (c === "{") depth++;
    else if (c === "}") { depth--; if (!depth) break; }
  }
  return eval("(" + src.slice(open, i + 1) + ")");
}
const SITE_URL = "https://scorpioncodebr.github.io/cypheraudio/";
"""


def run_node(code, *args):
    node = shutil.which("node")
    if node is None:
        raise unittest.SkipTest("node not available")
    with tempfile.NamedTemporaryFile(
            "w", suffix=".cjs", delete=False, encoding="utf-8") as fh:
        fh.write(code)
        path = fh.name
    proc = subprocess.run([node, path, *args], capture_output=True,
                          text=True, timeout=60)
    assert proc.returncode == 0, proc.stdout + proc.stderr
    return proc.stdout


class TestAppJsNoLongerCarriesTheWords(unittest.TestCase):
    def test_only_the_fallback_keys_remain_defined(self):
        defined = set(re.findall(r"^    (rede\w+)\s*:", APP, re.M))
        self.assertEqual(defined, set(FALLBACK_KEYS))
        for key in MOVED_KEYS:
            self.assertNotRegex(
                APP, r"^    " + key + r"\s*:",
                key + " still defined in app.js")

    def test_long_network_texts_live_only_in_net_js(self):
        for frag in ("Ao conectar, sua prateleira fica visível",
                     "A rede se atualiza continuamente",
                     "When you connect, your shelf becomes visible",
                     "The network keeps updating"):
            self.assertNotIn(frag, APP, frag)
        for frag in ("Ao conectar, sua prateleira fica visível",
                     "A rede se atualiza continuamente",
                     "When you connect, your shelf becomes visible"):
            self.assertIn(frag, NET, frag)

    def test_net_js_defines_and_merges_before_init(self):
        self.assertIn("const NET_STR = {", NET)
        merge = NET.index("Object.assign(STR[netLang], NET_STR[netLang])")
        self.assertLess(NET.index("netLoaded = true;"), merge)
        self.assertLess(merge, NET.rindex("initNetwork();"))
        # NET_ERROR_KEYS was already net.js's own; nothing to move.
        self.assertIn("const NET_ERROR_KEYS = {", NET)
        self.assertNotIn("NET_ERROR_KEYS", APP)


class TestMergedDictionaryEqualsBaseline(unittest.TestCase):
    def test_merge_rebuilds_the_1661_dictionary(self):
        out = run_node(EXTRACT + r"""
const crypto = require("crypto");
const app = fs.readFileSync(process.argv[2], "utf8");
const net = fs.readFileSync(process.argv[3], "utf8");
const STR = extractObj(app, "const STR =");
const NET_STR = extractObj(net, "const NET_STR =");
for (const l of Object.keys(NET_STR)) {
  Object.assign(STR[l], NET_STR[l]);
}
const digest = (v) => {
  const s = typeof v === "function" ? v.toString() : String(v);
  return [typeof v === "function" ? "fn" : typeof v, s.length,
          crypto.createHash("sha256").update(s, "utf8")
            .digest("hex").slice(0, 16)];
};
const out = {};
for (const lang of ["pt", "en"]) {
  out[lang] = {};
  for (const k of Object.keys(STR[lang])) {
    if (k.startsWith("rede")) out[lang][k] = digest(STR[lang][k]);
  }
}
console.log(JSON.stringify(out));
""", str(SITE / "app.js"), str(SITE / "net.js"))
        merged = json.loads(out)
        self.assertEqual(merged, EXPECTED)

    def test_net_str_alone_carries_exactly_the_moved_keys(self):
        out = run_node(EXTRACT + r"""
const net = fs.readFileSync(process.argv[2], "utf8");
const NET_STR = extractObj(net, "const NET_STR =");
const out = {};
for (const lang of ["pt", "en"]) {
  out[lang] = Object.keys(NET_STR[lang]).sort();
}
console.log(JSON.stringify(out));
""", str(SITE / "net.js"))
        carried = json.loads(out)
        for lang in ("pt", "en"):
            self.assertEqual(carried[lang], sorted(MOVED_KEYS), lang)


class TestPublicPageWithoutNetJs(unittest.TestCase):
    """The real app.js, alone, on a public page (Node, stub DOM):
    it loads and renders (cycle 81), and the audited public-path
    rede* readers answer from the fallback keys, never undefined."""

    def test_public_load_and_audited_calls_do_not_throw(self):
        harness = r"""
const { readFileSync } = require("fs");
const vm = require("vm");
const appJs = readFileSync(process.argv[2], "utf8");
const shelf = JSON.parse(readFileSync(process.argv[3], "utf8"));
class El {
  constructor(tag) { this.tagName = tag || "div"; this.children = [];
    this.classList = { add() {}, remove() {}, toggle() {},
      contains: () => false };
    this.style = {}; this.dataset = {}; this.options = [];
    this.hidden = false; this.disabled = false; this.value = "0";
    this.textContent = ""; this.innerHTML = ""; }
  setAttribute() {} getAttribute() { return null; }
  addEventListener() {} appendChild(c) { this.children.push(c); return c; }
  querySelectorAll() { return []; } querySelector() { return null; }
  getBoundingClientRect() { return { top: 0 }; } focus() {}
  replaceChildren(...k) { this.children = k; }
}
const byId = {};
const audio = new El("audio");
audio.paused = true; audio.duration = NaN; audio.currentTime = 0;
audio.playbackRate = 1; audio.play = () => Promise.resolve();
audio.pause = () => {};
byId.audio = audio;
const documentStub = {
  documentElement: new El("html"), head: new El("head"),
  activeElement: null, hidden: false,
  getElementById: (id) => (byId[id] ||= new El()),
  createElement: (tag) => new El(tag),
  querySelectorAll: () => [], querySelector: () => null,
  addEventListener: () => {},
};
const created = [];
const realCreate = documentStub.createElement;
documentStub.createElement = (tag) => {
  const el = realCreate(tag); created.push(el); return el; };
const ctx = {
  document: documentStub, console, setTimeout, clearTimeout,
  setInterval: () => 0, clearInterval: () => {},
  localStorage: { getItem: () => null, setItem: () => {},
                  removeItem: () => {} },
  navigator: {},
  fetch: (url) => {
    if (String(url) !== "shelf.json") {
      throw new Error("public page fetched " + url); }
    return Promise.resolve({ ok: true,
      json: () => Promise.resolve(shelf) });
  },
};
ctx.window = { location: { hostname: "scorpioncodebr.github.io",
    protocol: "https:", hash: "", href: "https://x.test/" },
  addEventListener: () => {}, scrollTo: () => {},
  history: { replaceState: () => {}, state: null },
  setTimeout, clearTimeout, setInterval: ctx.setInterval };
ctx.window.window = ctx.window;
vm.createContext(ctx);
const probe = `
;(function () {
  const fail = (m) => { throw new Error("PROBE: " + m); };
  if (typeof STR[lang].redeExplain !== "undefined") {
    fail("redeExplain leaked onto the public page"); }
  if (curatorName("Prateleira VOX abcd1234")
      !== "Prateleira VOX abcd1234") fail("curatorName shelf name");
  if (curatorName("Prateleira VOX local")
      !== "Prateleira VOX local") fail("curatorName local");
  if (curatorName("Curador 0123456789ab\\u2026")
      !== "Curador 0123456789ab\\u2026") fail("curatorName fallback");
  if (curatorName("Prateleira VOX da Maria")
      !== "Prateleira VOX da Maria") fail("curatorName chosen name");
  if (licenseWord("my own work, shared freely")
      !== STR[lang].redeAddLicenseOwn) fail("licenseWord own work");
  if (licenseWord("Public domain")
      !== STR[lang].licensePublicDomain) fail("licenseWord PD");
  if (licenseWord("CC0") !== "CC0") fail("licenseWord CC0");
  renderNetSort();
  applyLang();
})();
`;
vm.runInContext(appJs + probe, ctx, { filename: "site/app.js" });
setTimeout(() => {
  const scripts = created.filter((el) => el.src);
  if (scripts.length) {
    console.error("public page created a script: " +
      scripts.map((s) => s.src).join(","));
    process.exit(1); }
  console.log("PUBLIC-OK");
}, 60);
"""
        with tempfile.TemporaryDirectory() as tmp:
            probe = Path(tmp) / "probe.cjs"
            probe.write_text(harness, encoding="utf-8")
            proc = subprocess.run(
                [shutil.which("node"), str(probe), str(SITE / "app.js"),
                 str(SITE / "shelf.json")],
                capture_output=True, text=True, timeout=60)
        self.assertEqual(proc.returncode, 0, proc.stdout + proc.stderr)
        self.assertIn("PUBLIC-OK", proc.stdout)


class TestPackagingStillConsistent(unittest.TestCase):
    def test_sw_shell_still_excludes_net_js(self):
        block = re.search(r"var SHELL = \[(.*?)\];", SW, re.S)
        self.assertIsNotNone(block)
        self.assertNotIn("net.js", block.group(1))
        self.assertIn('"app.js"', block.group(1))

    def test_winpackage_and_release_carry_net_js_once(self):
        win = (ROOT / "cypheraudio" / "winpackage.py").read_text(
            encoding="utf-8")
        self.assertIn('"app.js", "net.js"', win)
        rel = (ROOT / "packaging" / "build_release.py").read_text(
            encoding="utf-8")
        self.assertIn("net.js", rel)

    def test_public_saving_is_real(self):
        # The whole point: app.js alone is materially smaller than
        # the pair the installed app loads, in raw and gzip bytes.
        app_gz = len(gzip.compress(APP.encode("utf-8")))
        both_gz = len(gzip.compress((APP + NET).encode("utf-8")))
        self.assertLess(app_gz, both_gz)
        self.assertGreater(len(NET.encode("utf-8")), 150_000)


if __name__ == "__main__":
    unittest.main()
