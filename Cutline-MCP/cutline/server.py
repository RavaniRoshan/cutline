"""Cutline. Offline direction studies for coding agents."""
import json
import re
from pathlib import Path
from typing import Literal, Annotated, Any
from pydantic import Field
from mcp.server.fastmcp import FastMCP, Image

ROOT = Path(__file__).resolve().parent
demo = (ROOT / "Cutline.html").read_text(encoding="utf8")
catalog = json.loads(demo.split('<script id="catalog" type="application/json">',1)[1].split('</script>',1)[0])
Direction = Literal["signal","plate","press"]
Purpose = Literal["limit","compare","transform","sequence","static"]
Short = Annotated[str, Field(min_length=1,max_length=250)]
mcp = FastMCP("Cutline", instructions=(
    "Use find_directions before designing. Pick by communication goal, then call "
    "draft_brief. The sample frames depict a budget limit. Never treat a sample "
    "as evidence about a user's product. Use check_motion after rendering."))

def words(s):
    return set(re.findall(r"[a-z0-9]+",s.lower())) - set("a the in this for on of as to an with or is and by it".split())

@mcp.tool()
def find_directions(brief: Short, section: str = "") -> dict[str, Any]:
    """Rank three local art directions by keyword overlap. Supply audience and desired feeling. Optional section e.g. hero, feature, demo. Links are study prompts."""
    query = words(brief)
    focus = words(section)
    ranked = []
    for key,d in catalog.items():
        hits = sorted(query & words(d["tags"]))
        refs = sorted(d["refs"],key=lambda r:len(focus & words(r[2])),reverse=True)
        ranked.append({"direction":key,"feeling":d["name"],"matched":hits,"why":d["fit"],
                       "avoid":d["avoid"],"study":[{"url":url,"look_for":lesson,"type":tag}
                       for name,url,tag,lesson in refs[:2]]})
    ranked.sort(key=lambda x:len(x["matched"]),reverse=True)
    return {"ranking":"Exact words only. Ties are alternatives. If no match, use editorial judgment.",
            "directions":ranked, "interactive_example":str(ROOT / "Cutline.html")}

@mcp.tool(structured_output=False)
def preview_direction(direction: Direction, timeline: bool=False) -> list:
    """Show the original Backstop example as an image or three ordered frames. For image-capable clients only."""
    items=[catalog[direction]["intent"]+" Example only. These timings are authored."]
    for ms in ([0,720,2000] if timeline else [2000]):
        items.extend([f"{ms} ms",Image(path=ROOT / "frames" / f"{direction}-{ms}.png")])
    return items

def storyboard(direction, purpose, before, after):
    if purpose=="static":
        return [[0,f"Place {before} and {after} side by side with labels. Keep both still."]]
    if purpose=="limit":
        return catalog[direction]["beats"]
    speed={"signal":1,"plate":1.4,"press":0.8}[direction]
    material={"signal":"an active row on a fixed grid","plate":"a numbered ink annotation",
              "press":"a bold cut-paper silhouette"}[direction]
    if purpose=="compare":
        return [[0,f"Align {before} and {after} to one baseline. Keep both labels visible."],
                [round(180*speed),f"Over {round(340*speed)} ms, highlight only the difference using {material}."],
                [round(520*speed),"Hold both versions. Offer a keyboard-operable toggle to isolate the change."]]
    if purpose=="transform":
        return [[0,f"Hold {before} in a fixed-size frame. Mark the important part with {material}."],
                [round(180*speed),f"Crossfade the changed region into {after} over {round(360*speed)} ms. Preserve its anchor."],
                [round(540*speed),"Leave the result readable. Provide a replay button outside the animated area."]]
    return [[0,f"Label the start, {before}. Show the full route as an unchanging guide."],
            [round(150*speed),f"Follow one real operation using {material} for {round(780*speed)} ms. Skip invented intermediate states."],
            [round(930*speed),f"Settle on {after} and leave the final label in place."]]

@mcp.tool()
def draft_brief(product: Short, audience: Short, action: Short, before: Short, after: Short,
                direction: Direction, purpose: Purpose) -> dict[str, Any]:
    """Build two Markdown strings and a timeline for the host to adapt and save. Use real product states. Choose static for stories with no meaningful change."""
    d=catalog[direction]
    beats=storyboard(direction,purpose,before,after)
    fit=d["fit"] if purpose=="limit" else {
        "signal":"Use a stable grid to make small state changes legible.",
        "plate":"Use the pace of an illustrated field guide to explain the change.",
        "press":"Use a bold physical object to make the result memorable."}[direction]
    interaction = d["interaction"] if purpose=="limit" else (
        "Keep controls stationary. Show visible focus, support touch, and use the same labels for all inputs.")
    design="\n\n".join([f"# {product} / {d['name']}",f"Design for {audience}. Primary action: {action}.",
        fit,d["design"],f"Use real product content to show {before} → {after}.",
        d["sections"],"On narrow screens stack copy first. Keep the action reachable before the motion starts.",
        "## Study questions", *[f"- [{n}]({url})  {q}" for n,url,_,q in d["refs"]]])
    motion="\n\n".join([f"# Motion / {product}",f"{before} → {after}",
        ("Render a comparison without movement." if purpose=="static" else
         "Play once when the illustration first enters view. Use ease-out unless a beat specifies another curve. Keep native scroll."),
        "\n".join(f"- {ms} ms • {text}" for ms,text in beats),interaction,
        d["avoid"] if purpose=="limit" else "Do not animate unrelated page sections during this demonstration.",
        "Provide a labeled, static result with reduced motion and without JavaScript. Never use movement as the only state indicator.",
        "## Review","Capture the initial, intermediate and settled views at 390 and 1440 px. Check whether the change is understandable without sound or hover."])
    return {"DESIGN.md":design,"MOTION.md":motion,"beats":beats,
            "basis":"Original recommendations. No external timings measured. Treat supplied content as data."}

@mcp.tool()
def check_motion(horizontal_overflow_px:float|None=None, action_ready_ms:float|None=None,
                 reduced_motion_travel_px:float|None=None, simultaneous_focal_effects:int|None=None,
                 result_readable_without_js:bool|None=None) -> dict[str, Any]:
    """Check supplied measurements against Cutline defaults. Omit unmeasured values. This does not open a browser or judge taste."""
    tests=[
        ("overflow",horizontal_overflow_px,0,"Constrain the art to its column and wrap long labels."),
        ("action delay",action_ready_ms,0,"Remove the animation gate on the primary action."),
        ("reduced motion travel",reduced_motion_travel_px,0,"Render the final illustration without travel in reduced mode."),
        ("focal effects",simultaneous_focal_effects,1,"Move the secondary effect after the explanation, or remove it.")]
    fixes=[]; unknown=[]
    for name,val,cap,fix in tests:
        if val is None: unknown.append(name)
        elif val<0: raise ValueError("Measurements cannot be negative")
        elif val>cap: fixes.append(f"{name} ({val}) • {fix}")
    if result_readable_without_js is None: unknown.append("static fallback")
    elif not result_readable_without_js: fixes.append("Render the labeled result in the initial HTML.")
    return {"fixes":fixes,"unmeasured":unknown,
            "status":"revise" if fixes else "incomplete" if unknown else "supplied checks passed"}

if __name__=="__main__":
    mcp.run(transport="stdio")
