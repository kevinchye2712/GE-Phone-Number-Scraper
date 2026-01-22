import csv
import os
import time
import re
from selenium import webdriver
from selenium.webdriver.common.by import By
from selenium.webdriver.common.keys import Keys
from selenium.webdriver.chrome.service import Service
from webdriver_manager.chrome import ChromeDriverManager

# --- CONFIGURATION ---
SOURCE_FILE = 'data.csv'
OUTPUT_FILE = 'phone_numbers_found.csv'
SEARCH_URL = "https://epartner-my.greateasternlife.com/ePartner3_fpms/fpms/customerService/policyEnquiry.do"

def clean_text(text):
    if not text: return ""
    return re.sub(r'\s+', ' ', str(text)).strip()

def fix_malaysian_number(phone_str):
    """
    Standardizes numbers:
    - Removes non-digits
    - Adds '0' if it starts with '1' (e.g. 197527717 -> 0197527717)
    """
    digits = re.sub(r'\D', '', str(phone_str))
    if not digits: return None
    if digits.startswith('1'):
        digits = '0' + digits
    return digits

def find_search_box(driver):
    """Finds the search box and returns (Element, Frame_Index/ID)"""
    search_xpaths = [
        "//td[contains(text(), 'Policy No')]/following-sibling::td/input",
        "//input[@name='policyNo']"
    ]
    
    # Check Main Content
    driver.switch_to.default_content()
    for xpath in search_xpaths:
        try:
            el = driver.find_element(By.XPATH, xpath)
            if el.is_displayed(): return el, "MAIN"
        except: pass

    # Check Frames
    frames = driver.find_elements(By.TAG_NAME, "frame") + driver.find_elements(By.TAG_NAME, "iframe")
    for i, frame in enumerate(frames):
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(frame)
            for xpath in search_xpaths:
                try:
                    el = driver.find_element(By.XPATH, xpath)
                    if el.is_displayed(): return el, i
                except: pass
        except: continue
    return None, None

def check_if_details_page_loaded(driver):
    """
    Checks if we are ALREADY on the details page by looking for 'Mobile No'.
    Scans all frames.
    """
    # 1. Main Content
    driver.switch_to.default_content()
    if "Mobile No" in driver.page_source:
        return "MAIN"

    # 2. Frames
    frames = driver.find_elements(By.TAG_NAME, "frame") + driver.find_elements(By.TAG_NAME, "iframe")
    for i, frame in enumerate(frames):
        try:
            driver.switch_to.default_content()
            driver.switch_to.frame(frame)
            # We check page source for speed
            if "Mobile No" in driver.page_source:
                return i
        except: continue
    
    return None

def extract_mobile_from_frame(driver):
    """
    Extracts the mobile number from the CURRENT frame.
    Assumes driver is already switched to the correct frame/window.
    """
    try:
        # Strict XPath: Find 'Mobile No' cell, get the next cell
        mobile_cell = driver.find_element(By.XPATH, "//td[contains(., 'Mobile No')]/following-sibling::td")
        raw_text = clean_text(mobile_cell.text)
        return fix_malaysian_number(raw_text)
    except:
        return None

def main():
    options = webdriver.ChromeOptions()
    options.add_experimental_option("detach", True)
    driver = webdriver.Chrome(service=Service(ChromeDriverManager().install()), options=options)
    
    print("OPENING BROWSER...")
    driver.get("https://epartner-my.greateasternlife.com/en.html") 

    print("\n" + "="*60)
    print("🔴 STEP 1: LOG IN ONLY")
    print("1. Log in manually.")
    print("2. DO NOT Navigate anywhere. Just stay logged in.")
    print("3. Come back here and press ENTER.")
    print("="*60 + "\n")
    input("Press Enter to start...")

    if not os.path.exists(OUTPUT_FILE):
        with open(OUTPUT_FILE, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["Name", "Policy Number", "Mobile Number"])

    records = []
    try:
        with open(SOURCE_FILE, mode='r', encoding='utf-8-sig') as f:
            line = f.readline()
            f.seek(0)
            delim = '\t' if '\t' in line else ','
            reader = csv.reader(f, delimiter=delim)
            next(reader, None) 
            records = list(reader)
    except: return

    for i, row in enumerate(records):
        if not row: continue
        name = row[0]
        
        # ✅ THE FIX: Ensure it is ALWAYS 10 digits (adds leading zeros)
        policy_num = row[1].strip().zfill(10)

        print(f"[{i+1}/{len(records)}] {policy_num}...", end=" ", flush=True)

        try:
            # 1. Force Search Page
            driver.get(SEARCH_URL)
            
            # 2. Find Search Box
            box = None
            for attempt in range(3):
                box, frame_id = find_search_box(driver)
                if box: break
                time.sleep(1)

            if box:
                # 3. Perform Search
                try:
                    box.click()
                    box.send_keys(Keys.CONTROL + "a")
                    box.send_keys(Keys.DELETE)
                    box.send_keys(policy_num)
                    time.sleep(0.5)
                    box.send_keys(Keys.RETURN)
                    time.sleep(3) # Wait for page load/redirect
                except:
                    print("❌ Error typing")
                    continue
                
                # --- CHECK RESULTS ---
                
                # 4. Check: Are we ALREADY on the details page? (Direct Redirect)
                details_frame = check_if_details_page_loaded(driver)
                
                if details_frame is not None:
                    # ✅ DIRECT HIT! We are already there.
                    driver.switch_to.default_content()
                    if details_frame != "MAIN":
                        frames = driver.find_elements(By.TAG_NAME, "frame") + driver.find_elements(By.TAG_NAME, "iframe")
                        driver.switch_to.frame(frames[details_frame])
                    
                    mobile = extract_mobile_from_frame(driver)
                    print(f"📞 {mobile} (Direct Hit)")
                    
                    with open(OUTPUT_FILE, "a", newline="", encoding="utf-8") as f:
                        writer = csv.writer(f)
                        writer.writerow([name, policy_num, mobile])
                        
                else:
                    # ⚠️ No Direct Hit? Look for a Link.
                    try:
                        # Hunt for link logic (Scanning frames)
                        link_found = False
                        driver.switch_to.default_content()
                        frames = driver.find_elements(By.TAG_NAME, "frame") + driver.find_elements(By.TAG_NAME, "iframe")
                        
                        # Add main content to search list
                        search_targets = ["MAIN"] + list(range(len(frames)))
                        
                        for target in search_targets:
                            try:
                                driver.switch_to.default_content()
                                if target != "MAIN":
                                    driver.switch_to.frame(frames[target])
                                
                                link = driver.find_element(By.PARTIAL_LINK_TEXT, policy_num)
                                link.click()
                                time.sleep(3)
                                link_found = True
                                break # Stop looking, we clicked it
                            except: pass
                        
                        if link_found:
                            # Re-find the frame with "Mobile No"
                            details_frame = check_if_details_page_loaded(driver)
                            if details_frame is not None:
                                driver.switch_to.default_content()
                                if details_frame != "MAIN":
                                    frames = driver.find_elements(By.TAG_NAME, "frame") + driver.find_elements(By.TAG_NAME, "iframe")
                                    driver.switch_to.frame(frames[details_frame])
                                
                                mobile = extract_mobile_from_frame(driver)
                                print(f"📞 {mobile} (Via Link)")
                                
                                with open(OUTPUT_FILE, "a", newline="", encoding="utf-8") as f:
                                    writer = csv.writer(f)
                                    writer.writerow([name, policy_num, mobile])
                            else:
                                print("⚠️ Details page empty?")
                        else:
                            print("⚠️ Not found (No Link & No Direct Page)")
                            with open(OUTPUT_FILE, "a", newline="", encoding="utf-8") as f:
                                writer = csv.writer(f)
                                writer.writerow([name, policy_num, "Not Found"])

                    except Exception as e:
                        print(f"❌ Error: {e}")

            else:
                print("❌ Search box not found")

        except Exception as e:
            print(f"❌ Error: {e}")

    print("\n--- JOB COMPLETE ---")

if __name__ == "__main__":
    main()