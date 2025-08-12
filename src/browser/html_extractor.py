import logging
import re
from typing import Any

from bs4 import BeautifulSoup, Tag
from playwright.async_api import Page

from src.core.models import DataSelector

logger = logging.getLogger(__name__)


class HTMLExtractor:
    def __init__(self, html_content: str | None = None):
        self.html_content = html_content
        self.soup: BeautifulSoup | None = None
        if html_content:
            self.soup = BeautifulSoup(html_content, "lxml")

    def set_html(self, html_content: str) -> None:
        self.html_content = html_content
        self.soup = BeautifulSoup(html_content, "lxml")

    async def extract_from_page(self, page: Page, selector: DataSelector) -> Any:
        if selector.selector_type == "css":
            return await self._extract_css_from_page(page, selector)
        elif selector.selector_type == "xpath":
            return await self._extract_xpath_from_page(page, selector)
        elif selector.selector_type == "text":
            return await self._extract_text_from_page(page, selector)
        else:
            raise ValueError(f"Unknown selector type: {selector.selector_type}")

    async def _extract_css_from_page(self, page: Page, selector: DataSelector) -> Any:
        if selector.multiple:
            elements = await page.query_selector_all(selector.selector)
            results = []
            for element in elements:
                value = await self._get_element_value(element, selector.attribute)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                results.append(value)
            return results
        else:
            element = await page.query_selector(selector.selector)
            if element:
                value = await self._get_element_value(element, selector.attribute)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                return value
            return None

    async def _extract_xpath_from_page(self, page: Page, selector: DataSelector) -> Any:
        script = f"""
        () => {{
            const xpath = "{selector.selector}";
            const multiple = {str(selector.multiple).lower()};
            const attribute = "{selector.attribute or ''}";
            
            const result = document.evaluate(
                xpath,
                document,
                null,
                multiple ? XPathResult.ORDERED_NODE_SNAPSHOT_TYPE : XPathResult.FIRST_ORDERED_NODE_TYPE,
                null
            );
            
            if (multiple) {{
                const values = [];
                for (let i = 0; i < result.snapshotLength; i++) {{
                    const node = result.snapshotItem(i);
                    values.push(attribute ? node.getAttribute(attribute) : node.textContent);
                }}
                return values;
            }} else {{
                const node = result.singleNodeValue;
                return node ? (attribute ? node.getAttribute(attribute) : node.textContent) : null;
            }}
        }}
        """
        value = await page.evaluate(script)
        if selector.transform and value:
            if isinstance(value, list):
                value = [self._apply_transform(v, selector.transform) for v in value]
            else:
                value = self._apply_transform(value, selector.transform)
        return value

    async def _extract_text_from_page(self, page: Page, selector: DataSelector) -> Any:
        text_content = await page.text_content("body")
        pattern = selector.selector

        if selector.multiple:
            matches = re.findall(pattern, text_content)
            if selector.transform:
                matches = [self._apply_transform(m, selector.transform) for m in matches]
            return matches
        else:
            match = re.search(pattern, text_content)
            if match:
                value = match.group(0)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                return value
            return None

    async def _get_element_value(self, element, attribute: str | None) -> str:
        if attribute:
            return await element.get_attribute(attribute)
        else:
            return await element.text_content()

    def extract_from_soup(self, selector: DataSelector) -> Any:
        if not self.soup:
            raise ValueError("No HTML content set")

        if selector.selector_type == "css":
            return self._extract_css_from_soup(selector)
        elif selector.selector_type == "xpath":
            logger.warning("XPath not fully supported in BeautifulSoup, using CSS selector fallback")
            return self._extract_css_from_soup(selector)
        elif selector.selector_type == "text":
            return self._extract_text_from_soup(selector)
        else:
            raise ValueError(f"Unknown selector type: {selector.selector_type}")

    def _extract_css_from_soup(self, selector: DataSelector) -> Any:
        if selector.multiple:
            elements = self.soup.select(selector.selector)
            results = []
            for element in elements:
                value = self._get_soup_element_value(element, selector.attribute)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                results.append(value)
            return results
        else:
            element = self.soup.select_one(selector.selector)
            if element:
                value = self._get_soup_element_value(element, selector.attribute)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                return value
            return None

    def _extract_text_from_soup(self, selector: DataSelector) -> Any:
        text_content = self.soup.get_text()
        pattern = selector.selector

        if selector.multiple:
            matches = re.findall(pattern, text_content)
            if selector.transform:
                matches = [self._apply_transform(m, selector.transform) for m in matches]
            return matches
        else:
            match = re.search(pattern, text_content)
            if match:
                value = match.group(0)
                if selector.transform:
                    value = self._apply_transform(value, selector.transform)
                return value
            return None

    def _get_soup_element_value(self, element: Tag, attribute: str | None) -> str:
        if attribute:
            return element.get(attribute, "")
        else:
            return element.get_text(strip=True)

    def _apply_transform(self, value: str, transform: str) -> Any:
        if not value:
            return value

        transform_lower = transform.lower()

        if transform_lower == "int":
            return self._extract_number(value, int)
        elif transform_lower == "float":
            return self._extract_number(value, float)
        elif transform_lower == "strip":
            return value.strip()
        elif transform_lower == "lower":
            return value.lower()
        elif transform_lower == "upper":
            return value.upper()
        elif transform_lower.startswith("regex:"):
            pattern = transform[6:]
            match = re.search(pattern, value)
            return match.group(0) if match else value
        elif transform_lower.startswith("replace:"):
            parts = transform[8:].split(",", 1)
            if len(parts) == 2:
                return value.replace(parts[0], parts[1])
            return value
        else:
            return value

    def _extract_number(self, value: str, num_type: type) -> float | int | None:
        cleaned = re.sub(r"[^\d.-]", "", value)
        try:
            return num_type(cleaned)
        except (ValueError, TypeError):
            return None

    def find_data_patterns(self) -> dict[str, list[str]]:
        if not self.soup:
            raise ValueError("No HTML content set")

        patterns = {
            "json_ld": [],
            "meta_tags": [],
            "data_attributes": [],
            "microdata": [],
            "tables": [],
            "lists": [],
        }

        scripts = self.soup.find_all("script", type="application/ld+json")
        for script in scripts:
            if script.string:
                patterns["json_ld"].append(script.string)

        meta_tags = self.soup.find_all("meta")
        for meta in meta_tags:
            if meta.get("property") or meta.get("name"):
                patterns["meta_tags"].append(str(meta))

        all_elements = self.soup.find_all(attrs={"data-": True})
        for elem in all_elements:
            for attr, value in elem.attrs.items():
                if attr.startswith("data-"):
                    patterns["data_attributes"].append(f"{attr}={value}")

        microdata = self.soup.find_all(attrs={"itemscope": True})
        for item in microdata:
            patterns["microdata"].append(str(item)[:200])

        tables = self.soup.find_all("table")
        patterns["tables"] = [f"Table with {len(t.find_all('tr'))} rows" for t in tables]

        lists = self.soup.find_all(["ul", "ol"])
        patterns["lists"] = [f"List with {len(list_elem.find_all('li'))} items" for list_elem in lists]

        return patterns

    def extract_structured_data(self) -> dict[str, Any]:
        if not self.soup:
            raise ValueError("No HTML content set")

        structured_data = {
            "title": None,
            "description": None,
            "images": [],
            "links": [],
            "json_ld": [],
            "open_graph": {},
            "twitter_card": {},
        }

        title_tag = self.soup.find("title")
        if title_tag:
            structured_data["title"] = title_tag.get_text(strip=True)

        meta_desc = self.soup.find("meta", attrs={"name": "description"})
        if meta_desc:
            structured_data["description"] = meta_desc.get("content")

        images = self.soup.find_all("img")
        structured_data["images"] = [img.get("src") for img in images if img.get("src")]

        links = self.soup.find_all("a")
        structured_data["links"] = [link.get("href") for link in links if link.get("href")]

        scripts = self.soup.find_all("script", type="application/ld+json")
        for script in scripts:
            if script.string:
                try:
                    import json
                    data = json.loads(script.string)
                    structured_data["json_ld"].append(data)
                except Exception:
                    pass

        og_tags = self.soup.find_all("meta", property=re.compile(r"^og:"))
        for tag in og_tags:
            prop = tag.get("property", "").replace("og:", "")
            structured_data["open_graph"][prop] = tag.get("content")

        twitter_tags = self.soup.find_all("meta", attrs={"name": re.compile(r"^twitter:")})
        for tag in twitter_tags:
            name = tag.get("name", "").replace("twitter:", "")
            structured_data["twitter_card"][name] = tag.get("content")

        return structured_data
