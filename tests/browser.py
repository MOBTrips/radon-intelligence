"""Render the bundled panel and all card modes against synthetic service data."""

from io import BytesIO
from pathlib import Path

from PIL import Image
from playwright.sync_api import sync_playwright

root = Path("custom_components/radon_intelligence")
with sync_playwright() as p:
    browser = p.chromium.launch(channel="chrome", headless=True)
    page = browser.new_page()
    page.set_default_timeout(2500)
    page.on("console", lambda msg: print("Console", msg.text[:300], flush=True))
    errors = []
    page.on("pageerror", lambda e: errors.append(str(e)))
    svg = (root / "www/mark.svg").read_text()
    page.set_content(
        '<body style="margin:0">'
        + svg.replace("<svg ", '<svg width="512" height="512" ')
        + "</body>"
    )
    icon = Image.open(BytesIO(page.locator("svg").screenshot(omit_background=True)))
    for size, name in [(256, "icon"), (512, "icon@2x")]:
        icon.resize((size, size), Image.Resampling.LANCZOS).save(root / f"brand/{name}.png")
    page.locator("svg rect").evaluate("""el => {
        el.setAttribute("stroke", "#60e2c2");
        el.setAttribute("stroke-width", "4");
        el.setAttribute("x", "2");
        el.setAttribute("y", "2");
        el.setAttribute("width", "124");
        el.setAttribute("height", "124");
    }""")
    dark = Image.open(BytesIO(page.locator("svg").screenshot(omit_background=True)))
    for size, name in [(256, "dark_icon"), (512, "dark_icon@2x")]:
        dark.resize((size, size), Image.Resampling.LANCZOS).save(root / f"brand/{name}.png")
    page.route(
        "http://test/**",
        lambda r: (
            r.fulfill(body=svg, content_type="image/svg+xml")
            if r.request.url.endswith(".svg")
            else r.fulfill(
                body="<style>body{margin:0;font-family:system-ui}</style>", content_type="text/html"
            )
        ),
    )
    page.goto("http://test/")
    page.add_script_tag(path=str(root / "www/radon.js"), type="module")
    page.wait_for_function("Boolean(customElements.get('radon-intelligence-panel'))")
    page.evaluate("""()=>{
    const t=1767146400,rooms={},points=[];
    for(let i=0;i<168;i++)points.push([t+(i-168)*3600,{power:i%23<4?104:0}]);
    for(let i=0;i<3;i++){
    let id='sensor.unit_'+i;
    let value=[1.22,1.53,1.06][i];
    rooms[id]={name:['Studio','Library','Bedroom'][i],floor:'Lower floor',value,level:'Below watch',window:i===2?24:1,severity:0,rising:!i,peak_time:t+12000,issued:t,
    forecast:Object.fromEntries([1,3,6,12,24].map(h=>[h,{due:t+h*3600,value:value+Math.sin(h)*.3,model:'ridge',low:value-.4,high:value+.4}]))};
    points.forEach(([t,r],j)=>r[id]=value+Math.cos(j/11)*.24+Math.sin(j*.25+i)*.13+Math.sin(j*2+i)*.035)
    }
    const data={rooms,now:t,units:'pCi/L',home:{highest:'Library',count:3,total:3,value:1.53,peak:1.84},floors:{'Lower floor':{highest:'Library',count:3,total:3}},ventilation:{mode:'Monitor Only',power:0,on:false,reason:'No demand',block:'Outdoor moisture',energy:{}},environment:{co2:530,wind:2.5},events:{},learning:'Evaluated',storage:{bytes:123000,cap:100000000},mode_options:['Monitor Only']};
    window.stub={callWS:async m=>({response:({homes:{homes:{lab:'North House'}},history:{points},snapshot:data,compare:{models:{}},records:{records:{}},ask:{text:'Example'},simulate:{requested:16}})[m.service_data.operation]})};
    window.el=document.createElement('radon-intelligence-panel');document.body.append(el);el.hass=stub;
    }""")
    for width in (1230, 390):
        page.set_viewport_size({"width": width, "height": 940})
        for tab in [
            "Overview",
            "Rooms",
            "Forecast",
            "Environment",
            "Ventilation",
            "Intelligence",
            "Experiments",
            "Reports",
            "Settings",
        ]:
            page.locator('nav button[data-do="' + tab + '"]').click(timeout=3000)
            page.wait_for_timeout(130)
            print(
                tab,
                page.evaluate("el.tab"),
                page.locator("body").inner_text()[:125],
                errors,
                flush=True,
            )
            assert page.locator("main").count(), (tab, page.locator("body").inner_text())
            assert page.evaluate("document.body.scrollWidth<=innerWidth"), tab
            if tab == "Overview":
                page.screenshot(path=f".dev/overview-{width}.png")
                page.locator('[data-do="1"]').click()
                page.locator('[data-do="7"]').click()
            if tab == "Intelligence":
                page.locator('[data-do="ask"]').click()
                assert "Example" in page.locator("#notice").inner_text()
    page.evaluate("el.remove()")
    for mode in [
        "Overview",
        "Monitor",
        "Forecast",
        "Exposure",
        "Ventilation",
        "Environment",
        "Accuracy",
        "Intelligence",
        "Comparison",
        "Compact",
    ]:
        page.evaluate(
            """mode=>{el=document.createElement('radon-intelligence-card');el.setConfig({mode});el.hass=stub;document.body.append(el)}""",
            mode,
        )
        page.wait_for_selector("main", timeout=2000)
        page.evaluate("el.remove()")
    assert not errors, errors
    browser.close()
    print("BROWSER PASS")
