"""Offline field and CMS regression tests. Does not create a provisioning profile or sign an app."""
import datetime,subprocess,tempfile
from pathlib import Path
from compare_signing import cms,openssl,snapshot,compare
from check_ipa import profile_check
from test_signing import denied

def validate_fields():
    fields={"application-identifier":"EXAMPLE123.org.localtest.*",
            "com.apple.developer.team-identifier":"EXAMPLE123",
            "get-task-allow":False,"keychain-access-groups":["EXAMPLE123.*"]}
    expiry=datetime.datetime.now(datetime.timezone.utc)+datetime.timedelta(days=1)
    profile={"TeamIdentifier":["EXAMPLE123"],"ExpirationDate":expiry,"ApplicationIdentifierPrefix":["EXAMPLE123"],
             "Entitlements":fields,"ProvisionedDevices":["LOCAL-TEST"]}
    bid="org.localtest.orchideditor"
    ent={**fields,"application-identifier":"EXAMPLE123."+bid,"keychain-access-groups":["EXAMPLE123."+bid]}
    profile_check(profile,ent,bid)
    profile_check({**profile,"Platform":["iOS"]},ent,bid)
    enterprise={k:v for k,v in profile.items() if k!="ProvisionedDevices"}
    profile_check({**enterprise,"ProvisionsAllDevices":True},ent,bid)
    for p,e,b,reason in [
        ({"TeamIdentifier":[]},{},bid,"team mismatch"),
        ({},{},bid+".different","bundle id mismatch"),
        ({"ExpirationDate":expiry-datetime.timedelta(days=2)},{},bid,"expired profile"),
        ({"ProvisionedDevices":[]},{},bid,"no devices"),
        ({"ProvisionedDevices":"LOCAL-TEST"},{},bid,"no devices"),
        ({"ProvisionsAllDevices":True},{},bid,"conflicting"),
        ({"Platform":["OSX"]},{},bid,"missing iOS"),
        ({"Platform":"iOS"},{},bid,"missing iOS"),
        ({"TeamIdentifier":"EXAMPLE123"},{},bid,"team mismatch"),
        ({"ApplicationIdentifierPrefix":"EXAMPLE123"},{},bid,"bundle id mismatch"),
        ({},{"get-task-allow":0},bid,"manual review"),
        ({},{"keychain-access-groups":["EXAMPLE123.*"]},bid,"unauthorized"),
        ({"Entitlements":{**fields,"application-identifier":"EXAMPLE123.org.?????test.*"}},{},bid,"App ID not authorized"),
        ({},{"get-task-allow":True},bid,"unauthorized"),
        ({},{"keychain-access-groups":["ANOTHER123.*"]},bid,"unauthorized"),
        ({},{"unused-capability":True},bid,"absent in profile"),
        ({"Entitlements":{**fields,"application-identifier":"EXAMPLE123.another.*"}},{},bid,"App ID not authorized")]:
        denied(lambda:profile_check({**profile,**p},{**ent,**e},b),reason)

def validate_cms():
    # An ephemeral self-signed test-only certificate. It is not an Apple identity.
    with tempfile.TemporaryDirectory() as tmp:
        def run(args,body=None):
            return subprocess.run([openssl(),*args],input=body,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  check=True,cwd=tmp,timeout=25).stdout
        run(["req","-new","-newkey","rsa:2048","-nodes","-x509","-days","1","-subj","/CN=Local CMS Unit Test Only",
             "-keyout","temp.key","-out","temp.pem"])
        cert=run(["x509","-in","temp.pem","-outform","DER"])
        msg=b"Local CMS regression check. Discard after test."
        for detached in [True,False]:
            env=run(["cms","-sign","-binary","-outform","DER","-signer","temp.pem","-inkey","temp.key",
                     "-md","sha256",*([] if detached else ["-nodetach"])],msg)
            data,signer=cms(env,msg if detached else None)
            assert data==msg and signer==cert
            if detached:denied(lambda:cms(env,b"changed"),"CMS cryptographic integrity")
            else:denied(lambda:cms(env.replace(msg,b"Z"*len(msg))),"CMS cryptographic integrity")
        print("CMS_TEST_PASS attached, detached, signer comparison and modified content rejected")
def validate_exports(folder):
    for label,original,control in [('unchanged','Orchard-01.ipa','Orchard-resign.ipa'),
                                   ('edited','Orchard-03.ipa','Updated-resign.ipa'),
                                   ('mixed','Pulse-01.ipa','Pulse-resign.ipa')]:
        if not (folder/original).is_file():continue
        before=snapshot(folder/original,editor_export=True)
        after=snapshot(folder/control)
        compare(before,after)
        denied(lambda:snapshot(folder/control,True,editor_export=True),"must be personally signed")
        print('HOST_PACKAGE_MATCH',label)
    denied(lambda:compare(snapshot(folder/'Orchard-01.ipa',editor_export=True),snapshot(folder/'Updated-resign.ipa')),"mismatch: text")

if __name__=="__main__":
    import sys
    validate_fields()
    validate_cms()
    if len(sys.argv)>1:validate_exports(Path(sys.argv[1]))
    print("PROFILE_TEST_PASS field checks and local test data only; NB signing remains untested")
