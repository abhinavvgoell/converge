const {chromium}=require('playwright-core');
(async()=>{
const b=await chromium.launch({channel:'chrome',headless:true});
try{
const page=await b.newPage()
page.on('pageerror',e=>console.log(e.message))
page.on('response',r=>{if(r.status()>=400)console.log(r.status(),r.url())})
await page.goto('https://converge-harness.vercel.app/')
await page.locator('a.primary').first().click()
await page.waitForSelector('#app h1,#app button.secondary',{timeout:65000})
await page.getByText('Cloud API · Connected').waitFor({timeout:65000})
}finally{await b.close()}
})()
