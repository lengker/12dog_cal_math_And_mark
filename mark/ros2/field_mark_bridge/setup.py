from setuptools import find_packages, setup

package_name = "field_mark_bridge"

setup(
    name=package_name,
    version="0.1.0",
    packages=find_packages(exclude=["test"]),
    data_files=[
        ("share/ament_index/resource_index/packages", ["resource/" + package_name]),
        ("share/" + package_name, ["package.xml"]),
    ],
    install_requires=["setuptools"],
    zip_safe=True,
    maintainer="user",
    maintainer_email="user@todo.todo",
    description="场地标注结果 ROS2 桥接",
    license="MIT",
    tests_require=["pytest"],
    entry_points={
        "console_scripts": [
            "field_marker_receiver = field_mark_bridge.receiver_node:main",
        ],
    },
)
