#!/usr/bin/env python3
"""
Enhanced Test Implementation for Financial Sentiment Dashboard
Tests all major components: Backend API, Frontend, Database
"""

import requests
import json
import time
import sys
from datetime import datetime
from typing import Dict, List, Any
import os


class DashboardTester:
    def __init__(self, base_url: str = "http://localhost:8000"):
        self.base_url = base_url
        self.results = {
            "tests": [],
            "summary": {
                "total": 0,
                "passed": 0,
                "failed": 0,
                "start_time": None,
                "end_time": None,
            },
        }
        self.session = requests.Session()

    def log_test(
        self, test_name: str, success: bool, details: str = "", response_time: float = 0
    ):
        """Log test result"""
        test_result = {
            "name": test_name,
            "success": success,
            "details": details,
            "response_time": response_time,
            "timestamp": datetime.now().isoformat(),
        }
        self.results["tests"].append(test_result)

        status = "✅ PASS" if success else "❌ FAIL"
        print(f"{status} {test_name} ({response_time:.2f}s)")
        if details and not success:
            print(f"   Details: {details}")

    def test_health_check(self) -> bool:
        """Test API health endpoint"""
        try:
            start_time = time.time()
            response = self.session.get(f"{self.base_url}/health")
            response_time = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                details = f"Status: {data.get('status')}"
                self.log_test("Health Check", True, details, response_time)
                return True
            else:
                self.log_test(
                    "Health Check",
                    False,
                    f"Status code: {response.status_code}",
                    response_time,
                )
                return False
        except Exception as e:
            self.log_test("Health Check", False, str(e), 0)
            return False

    def test_api_endpoints(self) -> bool:
        """Test all major API endpoints"""
        endpoints = [
            ("/api/sentiment/summary", "Sentiment Summary"),
            ("/api/sentiment/timeline", "Sentiment Timeline"),
            ("/api/correlation/analysis", "Correlation Analysis"),
            ("/api/stocks/prices", "Stock Prices"),
            ("/api/news/latest", "Latest News"),
            ("/api/dashboard/stats", "Dashboard Stats"),
        ]

        all_success = True
        for endpoint, name in endpoints:
            try:
                start_time = time.time()
                response = self.session.get(f"{self.base_url}{endpoint}")
                response_time = time.time() - start_time

                if response.status_code == 200:
                    data = response.json()
                    details = f"Data received: {len(str(data))} chars"
                    self.log_test(f"API {name}", True, details, response_time)
                else:
                    self.log_test(
                        f"API {name}",
                        False,
                        f"Status: {response.status_code}",
                        response_time,
                    )
                    all_success = False
            except Exception as e:
                self.log_test(f"API {name}", False, str(e), 0)
                all_success = False

        return all_success

    def test_metrics_endpoint(self) -> bool:
        """Test metrics endpoint"""
        try:
            start_time = time.time()
            response = self.session.get(f"{self.base_url}/metrics")
            response_time = time.time() - start_time

            if response.status_code == 200:
                content = response.text
                if "# HELP" in content:
                    details = "Prometheus metrics found"
                    self.log_test("Metrics Endpoint", True, details, response_time)
                    return True
                else:
                     self.log_test("Metrics Endpoint", False, "Invalid content", response_time)
                     return False
            else:
                self.log_test(
                    "Metrics Endpoint",
                    False,
                    f"Status: {response.status_code}",
                    response_time,
                )
                return False
        except Exception as e:
            self.log_test("Metrics Endpoint", False, str(e), 0)
            return False

    def test_frontend_accessibility(self) -> bool:
        """Test if frontend is accessible"""
        try:
            frontend_url = "http://localhost:3000"
            start_time = time.time()
            response = requests.get(frontend_url, timeout=5)
            response_time = time.time() - start_time

            if response.status_code == 200:
                self.log_test(
                    "Frontend Accessibility", True, "Frontend is running", response_time
                )
                return True
            else:
                self.log_test(
                    "Frontend Accessibility",
                    False,
                    f"Status: {response.status_code}",
                    response_time,
                )
                return False
        except Exception as e:
            self.log_test(
                "Frontend Accessibility", False, f"Frontend not accessible: {str(e)}", 0
            )
            return False

    def test_database_connection(self) -> bool:
        """Test database connection by checking if Stock Prices API returns data"""
        try:
            start_time = time.time()
            # We use the stock prices endpoint as a proxy for DB health since it queries the DB
            response = self.session.get(f"{self.base_url}/api/stocks/prices")
            response_time = time.time() - start_time

            if response.status_code == 200:
                data = response.json()
                if "stocks" in data and len(data["stocks"]) > 0:
                    source = data.get("data_source", "unknown")
                    self.log_test(
                        "Database Connection",
                        True,
                        f"Data Source: {source}",
                        response_time,
                    )
                    return True
                else:
                    self.log_test(
                        "Database Connection",
                        False,
                        "No stock data returned",
                        response_time,
                    )
                    return False
            else:
                self.log_test(
                    "Database Connection",
                    False,
                    f"API Error: {response.status_code}",
                    response_time,
                )
                return False
        except Exception as e:
            self.log_test("Database Connection", False, str(e), 0)
            return False

    def run_all_tests(self) -> Dict[str, Any]:
        """Run all tests and return results"""
        print("🚀 Starting MVP Verification Tests")
        print("=" * 50)

        self.results["summary"]["start_time"] = datetime.now().isoformat()

        tests = [
            ("Health Check", self.test_health_check),
            ("Database Connectivity", self.test_database_connection),
            ("API Endpoints", self.test_api_endpoints),
            ("Metrics Endpoint", self.test_metrics_endpoint),
            ("Frontend Accessibility", self.test_frontend_accessibility),
        ]

        for test_name, test_func in tests:
            try:
                success = test_func()
                self.results["summary"]["total"] += 1
                if success:
                    self.results["summary"]["passed"] += 1
                else:
                    self.results["summary"]["failed"] += 1
            except Exception as e:
                self.log_test(test_name, False, f"Test error: {str(e)}")
                self.results["summary"]["total"] += 1
                self.results["summary"]["failed"] += 1

        self.results["summary"]["end_time"] = datetime.now().isoformat()

        print("\n" + "=" * 50)
        print("📊 TEST SUMMARY")
        print("=" * 50)
        print(f"Total Tests: {self.results['summary']['total']}")
        print(f"Passed: {self.results['summary']['passed']} ✅")
        print(f"Failed: {self.results['summary']['failed']} ❌")

        success_rate = (
            (self.results["summary"]["passed"] / self.results["summary"]["total"]) * 100
            if self.results["summary"]["total"] > 0
            else 0
        )
        print(f"Success Rate: {success_rate:.1f}%")

        return self.results


def main():
    """Main function"""
    import argparse

    parser = argparse.ArgumentParser(description="Enhanced Dashboard Tester")
    parser.add_argument(
        "--url", default="http://localhost:8000", help="Backend API URL"
    )

    args = parser.parse_args()

    tester = DashboardTester(args.url)
    results = tester.run_all_tests()

    # Exit with error code if any tests failed
    if results["summary"]["failed"] > 0:
        sys.exit(1)
    else:
        print("\n🎉 All tests passed!")
        sys.exit(0)


if __name__ == "__main__":
    main()
