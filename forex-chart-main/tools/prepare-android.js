// Run after 'npx cap add android' (or sync) for a local Android build.
const fs=require('node:fs');
const path=require('node:path');
const app=path.resolve(__dirname,'../android/app');
const mf=path.join(app,'src/main/AndroidManifest.xml');
const gradle=path.join(app,'build.gradle');
const plugins=JSON.parse(fs.readFileSync(path.join(app,'src/main/assets/capacitor.plugins.json')));
if(!plugins.some(p=>p.pkg==='@capgo/capacitor-native-biometric'))throw Error('Missing native biometrics. Run npx cap sync android.');
let xml=fs.readFileSync(mf,'utf8');
if(!xml.includes('android.permission.USE_BIOMETRIC')){
  xml=xml.replace('<application','<uses-permission android:name="android.permission.USE_BIOMETRIC" />\n    <application');
}
if(!xml.includes('android.permission.USE_BIOMETRIC'))throw Error('Android manifest missing application');
fs.writeFileSync(mf,xml);
const v=require('../package.json').version;
const build=fs.readFileSync(gradle,'utf8')
  .replace(/versionCode \d+/, 'versionCode '+v.split('.')[0])
  .replace(/versionName "[^"]*"/, 'versionName "'+v+'"');
fs.writeFileSync(gradle,build);
console.log('Android biometrics and version '+v+' configured');
