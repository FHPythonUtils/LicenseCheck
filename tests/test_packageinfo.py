from __future__ import annotations

from pathlib import Path

import pytest
from packaging.requirements import Requirement

from licensecheck.license_matrix import licenseType
from licensecheck.models.constants import UNKNOWN
from licensecheck.models.license import L
from licensecheck.models.packageinfo import PackageInfo
from licensecheck.packageinforesolver import (
	LocalPackageInfo,
	PackageInfoManager,
	RemotePackageInfo,
	from_classifiers,
	normalize_license,
)

THISDIR = str(Path(__file__).resolve().parent)


@pytest.fixture
def package_info_manager() -> PackageInfoManager:
	"""Fixture to provide a PackageInfoManager instance."""
	return PackageInfoManager("https://pypi.org/")


@pytest.fixture
def local_package_info() -> LocalPackageInfo:
	return LocalPackageInfo(requests_package)


@pytest.fixture
def remote_package_info() -> RemotePackageInfo:
	return RemotePackageInfo("https://pypi.org/", requests_package)


def aux_packageinfo(package_name: str) -> PackageInfo:
	return PackageInfo(name=package_name)


requests_package = aux_packageinfo("requests")


def test_getPackageInfoLocal(local_package_info: LocalPackageInfo) -> None:
	try:
		name = local_package_info.get_name()
		assert name == "requests"
	except ModuleNotFoundError:
		assert True


def test_getPackageInfoPypi(remote_package_info: RemotePackageInfo) -> None:
	pkg = remote_package_info

	assert pkg.get_name() == "requests"
	assert pkg.get_author() == "Kenneth Reitz"
	assert pkg.get_license() == "Apache Software License"


def test_getPackageInfoLocalNotFound() -> None:
	pkg = LocalPackageInfo(aux_packageinfo("this_package_does_not_exist"))
	assert pkg.get_size() is None


def test_getPackagePypiLocalNotFound() -> None:
	pkg = RemotePackageInfo("https://pypi.org/", aux_packageinfo("this_package_does_not_exist"))
	assert pkg.get_size() is None


def test_unpinned_remote_package_skips_versioned_request(
	monkeypatch: pytest.MonkeyPatch,
) -> None:
	pkg = RemotePackageInfo("https://pypi.org", aux_packageinfo("sample"))
	requested_urls: list[str] = []

	def make_req(_self: RemotePackageInfo, url: str) -> tuple[int, dict[str, object]]:
		requested_urls.append(url)
		return 200, {}

	class ProjectResponseStub:
		@staticmethod
		def model_validate(data: dict[str, object]) -> dict[str, object]:
			return data

	monkeypatch.setattr("licensecheck.packageinforesolver.RemotePackageInfo.make_req", make_req)
	monkeypatch.setattr("licensecheck.packageinforesolver.ProjectResponse", ProjectResponseStub)
	pkg.lazy_fetch()

	assert requested_urls == ["https://pypi.org/pypi/sample/json"]


def test_getPackages(package_info_manager: PackageInfoManager) -> None:
	package_info_manager.reqs = {aux_packageinfo("requests")}
	packages = package_info_manager.getPackages()
	package = packages.pop()
	assert package.name == "requests"
	assert package.author == "Kenneth Reitz"
	assert package.license == "Apache Software License"


def test_getPackagesNotFound(package_info_manager: PackageInfoManager) -> None:
	package_info_manager.reqs = {aux_packageinfo("this_package_does_not_exist")}

	packages = package_info_manager.getPackages()
	package = packages.pop()

	assert package.name == "this-package-does-not-exist"
	assert package.errorCode == 404


def test_from_classifiers() -> None:
	lines = Path(f"{THISDIR}/data/pypiClassifiers.txt").read_text("utf-8").splitlines()
	licenses = [from_classifiers([rawLicense]) or UNKNOWN for rawLicense in lines]
	# Path(f"{THISDIR}/data/licenses.txt").write_text("\n".join(licenses), "utf-8")
	assert "\n".join(licenses) == Path(f"{THISDIR}/data/licenses.txt").read_text("utf-8")


def test_licenseFromEmptyClassifierlist() -> None:
	licenses = []
	licenses.append(from_classifiers([]))
	assert licenses == [None]


def test_getModuleSize() -> None:
	local_package_info = LocalPackageInfo(aux_packageinfo("this_package_does_not_exist"))
	local_package_info.get_size()


@pytest.mark.parametrize(
	("lice", "normalized"),
	[
		("mit", "mit"),
		("BSD-2-Clause", "BSD-2-Clause"),
		("BSD-2-Clause AND Apache-2.0", "Apache-2.0;; BSD-2-Clause"),
		(
			"BSD-2-Clause AND Apache-2.0 WITH LLVM-exception",
			"Apache-2.0 WITH LLVM-exception;; BSD-2-Clause",
		),
	],
)
def test_normalize_license(lice: str, normalized: str) -> None:
	assert normalize_license(lice) == normalized


@pytest.mark.parametrize(
	("classifier", "expected"),
	[
		("GNU General Public License v2 or later (GPLv2+)", {L.GPL_2_PLUS}),
		("GNU General Public License v3 or later (GPLv3+)", {L.GPL_3_PLUS}),
		("GNU Lesser General Public License v2 or later (LGPLv2+)", {L.LGPL_2_PLUS}),
		("GNU Lesser General Public License v3 or later (LGPLv3+)", {L.LGPL_3_PLUS}),
		("GNU Affero General Public License v3 or later (AGPLv3+)", {L.AGPL_3_PLUS}),
	],
)
def test_normalize_license_or_later_classifier(classifier: str, expected: set[L]) -> None:
	lice = from_classifiers([f"License :: OSI Approved :: {classifier}"])
	assert lice is not None
	assert licenseType(normalize_license(lice)) == expected


def test_unpinned_requirement_does_not_crash(package_info_manager: PackageInfoManager) -> None:
	package_info_manager.reqs = {Requirement("sample")}

	packages = package_info_manager.getPackages()
	package: PackageInfo = packages.pop()

	assert package.name == "sample"
	assert package.errorCode == 0
